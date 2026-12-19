"""HDR desktop duplication for Windows. Keep linear scRGB until SDR conversion."""

import ctypes as c
import struct
from contextlib import ExitStack
from functools import lru_cache
from uuid import UUID

import numpy as np
from PySide6.QtGui import QImage, QPixmap

Ptr = c.c_void_p
UInt = c.c_uint32
ref = c.byref
user = c.windll.user32


def white_levels():
    """Map physical monitor origins to SDR reference white (multiples of 80 nits)."""
    count, modes = UInt(), UInt()
    if user.GetDisplayConfigBufferSizes(2, ref(count), ref(modes)):
        return {}
    paths = c.create_string_buffer(72 * count.value)
    details = c.create_string_buffer(64 * modes.value)
    if user.QueryDisplayConfig(2, ref(count), paths, ref(modes), details, None):
        return {}
    levels = {}
    for i in range(count.value):
        path = paths.raw[72 * i : 72 * (i + 1)]

        def info(kind, size, path=path):
            b = c.create_string_buffer(size)
            b[:20] = struct.pack("<II", kind, size) + path[20:32]
            if user.DisplayConfigGetDeviceInfo(b):
                return None
            return struct.unpack_from("<I", b.raw, 20)[0]

        flags = info(9, 32)
        white = info(11, 24)
        idx = struct.unpack_from("<I", path, 12)[0]
        if flags and flags & 2 and white and idx < modes.value:
            origin = struct.unpack_from("<ii", details.raw, 64 * idx + 28)
            levels[origin] = white / 1000.0
    return levels


def check(hr):
    if hr < 0:
        raise OSError(f"DXGI error 0x{hr & 0xFFFFFFFF:08x}")


def call(obj, slot, types, *args, result=c.c_long):
    table = c.cast(obj, c.POINTER(c.POINTER(Ptr))).contents
    method = c.WINFUNCTYPE(result, Ptr, *types)(table[slot])
    return method(obj, *args)


def guid(value):
    return c.create_string_buffer(UUID(value).bytes_le)


def own(stack, obj):
    stack.callback(call, obj, 2, [], result=UInt)
    return obj


def query(stack, obj, iid):
    out = Ptr()
    check(call(obj, 0, [Ptr, Ptr], guid(iid), ref(out)))
    return own(stack, out)


def find_output(stack, origin):
    factory = Ptr()
    check(
        c.windll.dxgi.CreateDXGIFactory1(
            guid("770aae78-f26f-4dba-a829-253c83d1b387"), ref(factory)
        )
    )
    own(stack, factory)
    for i in range(32):
        adapter = Ptr()
        if call(factory, 12, [UInt, Ptr], i, ref(adapter)) < 0:
            break
        own(stack, adapter)
        for j in range(32):
            output = Ptr()
            if call(adapter, 7, [UInt, Ptr], j, ref(output)) < 0:
                break
            own(stack, output)
            desc = c.create_string_buffer(104)
            check(call(output, 7, [Ptr], desc))
            if struct.unpack_from("<ii", desc.raw, 64) == origin:
                return adapter, query(
                    stack, output, "80a07424-ab52-42eb-833c-0c42fd282d98"
                )
    raise OSError("Display unavailable")


@lru_cache(maxsize=8)
def srgb_lut(white):
    # Index by the bits of each FP16 component to avoid per-pixel powers.
    with np.errstate(invalid="ignore"):
        linear = (
            np.arange(65536, dtype=np.uint16).view(np.float16).astype(np.float32)
            / white
        )
        x = np.nan_to_num(linear).clip(0, 1)
        return np.rint(
            255 * np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)
        ).astype(np.uint8)


def capture(screen, white):
    geo = screen.geometry()
    with ExitStack() as stack:
        adapter, output = find_output(stack, (geo.x(), geo.y()))
        device, ctx = Ptr(), Ptr()
        check(
            c.windll.d3d11.D3D11CreateDevice(
                adapter, 0, None, 0, None, 0, 7, ref(device), None, ref(ctx)
            )
        )
        own(stack, device)
        own(stack, ctx)
        dup = Ptr()
        # IDXGIOutput5::DuplicateOutput1. Prefer R16G16B16A16_FLOAT over BGRA8.
        formats = (UInt * 2)(10, 87)
        check(
            call(
                output, 26, [Ptr, UInt, UInt, Ptr, Ptr], device, 0, 2, formats, ref(dup)
            )
        )
        own(stack, dup)
        resource = Ptr()
        frame = c.create_string_buffer(64)
        for attempt in range(5):
            check(call(dup, 8, [UInt, Ptr, Ptr], 500, frame, ref(resource)))
            if struct.unpack_from("<q", frame.raw)[0]:
                break
            call(resource, 2, [], result=UInt)
            check(call(dup, 14, []))
        else:
            raise OSError("Empty frames")
        stack.callback(call, dup, 14, [])
        own(stack, resource)
        tex = query(stack, resource, "6f15aaf2-d208-4e89-9ab4-489535d34f9c")
        desc = (UInt * 11)()
        call(tex, 10, [Ptr], desc, result=None)
        width, height = desc[:2]
        if (
            desc[4] != 10
            or width != round(geo.width() * screen.devicePixelRatio())
            or height != round(geo.height() * screen.devicePixelRatio())
        ):
            raise OSError(f"Unsupported display format {desc[4]}, {width} x {height}")
        desc[7:11] = [3, 0, 0x20000, 0]  # D3D11_USAGE_STAGING, CPU_ACCESS_READ
        staging = Ptr()
        check(call(device, 5, [Ptr, Ptr, Ptr], desc, None, ref(staging)))
        own(stack, staging)
        call(ctx, 47, [Ptr, Ptr], staging, tex, result=None)
        mapped = c.create_string_buffer(16)
        check(call(ctx, 14, [Ptr, UInt, UInt, UInt, Ptr], staging, 0, 1, 0, mapped))
        stack.callback(call, ctx, 15, [Ptr, UInt], staging, 0, result=None)
        addr, pitch = struct.unpack_from("<QI", mapped.raw)
        if not addr or pitch < width * 8:
            raise OSError("Invalid staging texture")
        data = (c.c_ubyte * (height * pitch)).from_address(addr)
        fp16 = np.ndarray(
            (height, width, 4), dtype=np.uint16, buffer=data, strides=(pitch, 8, 2)
        )
        rgb = srgb_lut(white)[fp16]
        rgb[:, :, 3] = 255
    image = QImage(rgb.data, width, height, width * 4, QImage.Format_RGBX8888)
    pix = QPixmap.fromImage(image)
    pix.setDevicePixelRatio(screen.devicePixelRatio())
    return pix
