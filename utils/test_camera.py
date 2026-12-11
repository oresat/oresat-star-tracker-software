#!/usr/bin/env python3
from pathlib import Path

from PIL import Image

capture_path = Path("/dev/prucam")

print(capture_path.stat())

x = 1280
y = 960

with capture_path.open("rb") as f:
    raw = f.read(y * x)
img = Image.frombytes("L", (x, y), raw)
img.save("test.png")
