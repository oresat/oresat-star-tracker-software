#!/usr/bin/env python3
import hashlib
from pathlib import Path

from PIL import Image

capture_path = Path("/dev/prucam")
print(capture_path.stat())

x = 1280
y = 960

with capture_path.open("rb") as f:
    print("Opened capture path")
    raw = f.read(y * x)
    print("Captured raw data")

sha256 = hashlib.sha256(raw).hexdigest()
print(sha256)

ctx_path = Path("/sys/devices/platform/prucam/context_settings")
with (ctx_path / "coarse_time").open() as ctx_fd:
    coarse = ctx_fd.readline().strip()
    print(coarse)
with (ctx_path / "fine_time").open() as ctx_fd:
    fine = ctx_fd.readline().strip()
    print(fine)

base_photo_name = Path(f"test_{coarse}_{fine}_{sha256[:8]}")

print(base_photo_name)

print("Saving data to bin")
with base_photo_name.with_suffix(".bin").open("wb") as f_copy:
    f_copy.write(raw)

print("Converting data to image")
img = Image.frombytes("L", (x, y), raw)
print("Saving image to file")
img.save(base_photo_name.with_suffix(".png"))
print("Done")
