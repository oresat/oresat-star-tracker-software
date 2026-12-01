from pathlib import Path

import numpy as np
from PIL import Image

capture_path = Path('/dev/prucam')

print(capture_path.stat())

with open(capture_path, 'rb') as f:
    raw = np.frombuffer(f.read(960 * 1280), np.uint8).reshape(960, 1280)

    img = Image.fromarray(raw)
    img.save('test.png')
