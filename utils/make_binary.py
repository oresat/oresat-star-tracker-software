#!/usr/bin/env python3
from pathlib import Path

from PIL import Image

color_img = Image.open("mock_img.png")
color_img = color_img.convert("L")
print(color_img.size)

with Path("mock_img.bin").open("wb") as fd:
    fd.write(color_img.tobytes())
