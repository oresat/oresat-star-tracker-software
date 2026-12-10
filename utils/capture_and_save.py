import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

capture_path = Path('/dev/prucam')

print(capture_path.stat())

with open(capture_path, 'rb') as f:
    print("Opened capture path")
    raw = np.frombuffer(f.read(960 * 1280), np.uint8).reshape(960, 1280)
    print("Captured raw data")
    sha256 = hashlib.sha256(raw).hexdigest()
    print(sha256)
    ctx_path = Path("/sys/devices/platform/prucam/context_settings")

    with open(ctx_path / "coarse_time") as ctx_fd:
        coarse = ctx_fd.readline().strip()
        print(coarse)
    with open(ctx_path / "fine_time") as ctx_fd:
        fine = ctx_fd.readline().strip()
        print(fine)

    base_photo_name = "_".join(["test", str(coarse), str(fine), sha256[:8]])

    print(base_photo_name)

    print("Saving data to bin")
    with open(base_photo_name + ".bin", 'wb') as f_copy:
        f_copy.write(raw)

    print("Converting data to image")
    img = Image.fromarray(raw)
    print("Saving image to file")
    img.save(base_photo_name + '.png')
    print("Done")
