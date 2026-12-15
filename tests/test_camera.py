from collections.abc import Generator
from importlib.resources import as_file, files
from pathlib import Path

import pytest

from oresat_star_tracker.camera import Camera, CameraError, ColorCamera, MockCamera


@pytest.fixture
def cap_dev() -> Generator[Path]:
    with as_file(files("oresat_star_tracker.data").joinpath("mock_img.bin")) as img:
        yield img


@pytest.fixture
def dev_ctx(tmp_path: Path) -> Path:
    (tmp_path / "x_size").write_text("1280", "ascii")
    (tmp_path / "y_size").write_text("960", "ascii")
    return tmp_path


@pytest.mark.parametrize("camera", [Camera, ColorCamera])
def test_camera(camera: type[Camera], cap_dev: Path, dev_ctx: Path) -> None:
    img = camera(cap_dev, dev_ctx).capture()
    assert img.ndim == 2


@pytest.mark.parametrize("camera", [Camera, ColorCamera])
def test_camera_failure(camera: type[Camera], cap_dev: Path, dev_ctx: Path) -> None:
    with pytest.raises(CameraError):
        camera(Path("invalid"), dev_ctx)
    with pytest.raises(CameraError):
        camera(cap_dev, Path("invalid"))

    cam = camera(cap_dev, dev_ctx)
    cam.cap_dev = Path("invalid")
    with pytest.raises(CameraError):
        cam.capture()


def test_mock_camera() -> None:
    img = MockCamera().capture()
    assert img.ndim == 2


def test_color_camera(cap_dev: Path, dev_ctx: Path) -> None:
    cam = ColorCamera(cap_dev, dev_ctx)
    rgb = cam.capture_rgb()
    assert rgb.ndim == 3
    assert rgb.shape[2] == 3


def test_color_camera_failure(cap_dev: Path, dev_ctx: Path) -> None:
    cam = ColorCamera(cap_dev, dev_ctx)
    cam.cap_dev = Path("invalid")
    with pytest.raises(CameraError):
        cam.capture_rgb()
