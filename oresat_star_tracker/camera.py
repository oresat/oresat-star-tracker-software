"""Star tracker AR013x camera"""

from importlib.resources import as_file, files
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import numpy.typing as npt
from olaf import logger


class CameraError(Exception):
    """An error has occured with camera"""


class Camera:
    """Star tracker AR013x camera."""

    def __init__(
        self,
        cap_dev: Path | None = None,
        dev_ctx: Path | None = None,
    ) -> None:
        """
        Parameters
        ----------
        cap_dev: path for image capture
        dev_ctx: path for camera context settings
        """

        self.cap_dev = cap_dev or Path("/dev/prucam")
        self.dev_ctx = dev_ctx or Path("/sys/devices/platform/prucam/context_settings")

        if not self.cap_dev.exists():
            logger.error(f"Could not find capture device at {self.cap_dev}")
            raise CameraError("cap_dev not found")

        if not self.dev_ctx.exists():
            logger.warning(f"Camera context {self.dev_ctx} does not exist, using default values.")
            raise CameraError("dev_ctx not found")

        logger.debug(f"Context settings path is set to {self.dev_ctx}")
        # Default resolution x_size: 1280, y_size: 960
        self.x_size = int((self.dev_ctx / "x_size").read_text())
        self.y_size = int((self.dev_ctx / "y_size").read_text())
        self.n_pixels = self.x_size * self.y_size
        logger.debug(f"Camera resolution is {self.x_size}x{self.y_size}, {self.n_pixels} total.")

    def capture(self) -> npt.NDArray[np.uint8]:
        """Capture a grayscale image.

        Raises
        ------
        CameraError
            failed to capture image

        Returns
        -------
        numpy.ndarray[np.uint8]
            image data in numpy array
        """

        logger.info("Capturing image...")
        try:
            with self.cap_dev.open("rb") as cam:
                data = cam.read(self.n_pixels)
        except Exception as e:
            raise CameraError from e
        logger.debug(f"Read {len(data)} from camera.")
        # Note: the camera reads the array as size (Y, X), NOT (X, Y)
        # for a grayscale camera, the grayscale is the raw pixel readout.
        return np.frombuffer(data, np.uint8).reshape(self.y_size, self.x_size)


class MockCamera(Camera):
    def __init__(self) -> None:
        with (
            as_file(files("oresat_star_tracker.data").joinpath("mock_img.bin")) as cap_dev,
            TemporaryDirectory() as tmpdir,
        ):
            dev_ctx = Path(tmpdir)
            (dev_ctx / "x_size").write_text("1280", "ascii")
            (dev_ctx / "y_size").write_text("960", "ascii")
            super().__init__(cap_dev, dev_ctx)


class ColorCamera(Camera):
    def capture_rgb(self) -> npt.NDArray[np.uint8]:
        """Capture an rgb image (y by x by 3)."""
        return _demosaicing_cfa_bayer_bilinear(super().capture())

    def capture(self) -> npt.NDArray[np.uint8]:
        """Capture a grayscale image (y by x by 1)."""
        color = self.capture_rgb()

        r, g, b = color[..., 0], color[..., 1], color[..., 2]
        # See https://www.w3.org/Graphics/Color/sRGB eqn 1.8
        return (0.114 * b + 0.587 * g + 0.299 * r).astype(np.uint8)


def _demosaicing_cfa_bayer_bilinear(cfa: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
    """
    Bilinear Bayer CFA Demosaicing.

    *Bayer* CFA (Color Filter Array) bilinear demosaicing.

    Parameters
    ----------
    cfa : np.ndarray[np.uint8]
        raw bayer filtered bytes

    References
    ----------
    -   :cite:`Losson2010c` : Losson, O., Macaire, L., & Yang, Y. (2010).
        Comparison of Color Demosaicing Methods. In Advances in Imaging and
        Electron Physics (Vol. 162, pp. 173-265). doi:10.1016/S1076-5670(10)62005-8
    """
    __copyright__ = "Copyright 2015 Colour Developers"  # noqa: F841
    __license__ = "BSD-3-Clause - https://opensource.org/licenses/BSD-3-Clause"  # noqa: F841

    # increase width to prevent overflow
    cfa_int = cfa.astype(np.int32)

    # pixels on the boundary lack color information from their neighbors,
    # so we crop the image when demosaicing.
    img = cfa_int[1:-1, 1:-1]
    h, w = img.shape

    # create non-copying shifted views of the interior matrix
    up = cfa_int[0:-2, 1:-1]
    down = cfa_int[2:, 1:-1]
    left = cfa_int[1:-1, 0:-2]
    right = cfa_int[1:-1, 2:]

    # diagonal views for Red/Blue cross-interpolation
    ul = cfa_int[0:-2, 0:-2]
    ur = cfa_int[0:-2, 2:]
    dl = cfa_int[2:, 0:-2]
    dr = cfa_int[2:, 2:]

    # initialize empty native channels for the cropped size
    R = np.zeros((h, w), dtype=np.int32)  # noqa: N806
    G = np.zeros((h, w), dtype=np.int32)  # noqa: N806
    B = np.zeros((h, w), dtype=np.int32)  # noqa: N806

    # mask out red, green, and blue channels from the cropped image
    B[0::2, 0::2] = img[0::2, 0::2]
    G[0::2, 1::2] = img[0::2, 1::2]
    G[1::2, 0::2] = img[1::2, 0::2]
    R[1::2, 1::2] = img[1::2, 1::2]

    # interpolate green channel (average 4 orthogonal neighbors)
    G_smooth = (up + down + left + right) // 4  # noqa: N806
    G[0::2, 0::2] = G_smooth[0::2, 0::2]  # Fill missing Green at Blue sites
    G[1::2, 1::2] = G_smooth[1::2, 1::2]  # Fill missing Green at Red sites

    # interpolate blue channel
    B[0::2, 1::2] = (left + right)[0::2, 1::2] // 2  # at G1 sites -> horizontal neighbors
    B[1::2, 0::2] = (up + down)[1::2, 0::2] // 2  # at G2 sites -> vertical neighbors
    B[1::2, 1::2] = (ul + ur + dl + dr)[1::2, 1::2] // 4  # at Red sites -> 4 diagonal neighbors

    # interpolate red channel
    R[0::2, 1::2] = (up + down)[0::2, 1::2] // 2  # At G1 sites -> vertical neighbors
    R[1::2, 0::2] = (left + right)[1::2, 0::2] // 2  # At G2 sites -> horizontal neighbors
    R[0::2, 0::2] = (ul + ur + dl + dr)[0::2, 0::2] // 4  # At Blue sites -> 4 diagonal neighbors

    # stack channels and clip to uint8
    return np.dstack(
        [
            np.clip(R, 0, 255).astype(np.uint8),
            np.clip(G, 0, 255).astype(np.uint8),
            np.clip(B, 0, 255).astype(np.uint8),
        ]
    )
