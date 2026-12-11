"""Star Tracker service"""

from enum import Enum
from io import BytesIO
from math import isnan
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time

import numpy as np
from olaf import Node, Service, logger, new_oresat_file
from PIL import Image

from ._lost_core import estimate
from .camera import Camera, CameraError, MockCamera


class State(Enum):
    """All star tracker states."""

    OFF = 0x0
    BOOT = 0x1
    STANDBY = 0x2
    LOW_POWER = 0x3
    STAR_TRACK = 0x4
    CAPTURE_ONLY = 0x5
    ERROR = 0xFF


STATE_TRANSISTIONS = {
    State.OFF: [State.BOOT],
    State.BOOT: [State.STANDBY],
    State.STANDBY: [State.LOW_POWER, State.STAR_TRACK, State.CAPTURE_ONLY],
    State.LOW_POWER: [State.STANDBY, State.STAR_TRACK, State.CAPTURE_ONLY],
    State.STAR_TRACK: [State.STANDBY, State.LOW_POWER, State.CAPTURE_ONLY, State.ERROR],
    State.CAPTURE_ONLY: [State.STANDBY, State.LOW_POWER, State.STAR_TRACK, State.ERROR],
    State.ERROR: [State.OFF],
}
"""Valid status transistions."""


class StarTrackerService(Service):
    """Star Tracker service."""

    node: Node

    def __init__(self, mock_camera: bool) -> None:
        super().__init__()

        self._state = State.BOOT

        self._mock_camera = mock_camera

        self._last_capture = None

    def on_start(self) -> None:
        """Save references to OD"""
        # TODO: determine if the camera should be a color camera.
        # Initializing the camera may throw an exception so it's done here in on_start to not
        # bring down the rest of olaf.
        if self._mock_camera:
            self._camera = MockCamera()
        else:
            self._camera = Camera()

        self.status_obj = self.node.od["status"]

        orientation_rec = self.node.od["orientation"]
        self._attitude_i_obj = orientation_rec["attitude_i"]
        self._attitude_j_obj = orientation_rec["attitude_j"]
        self._attitude_k_obj = orientation_rec["attitude_k"]
        self._attitude_real_obj = orientation_rec["attitude_real"]
        self._attitude_known_obj = orientation_rec["attitude_known"]
        self._time_stamp_obj = orientation_rec["time_since_midnight"]

        capture_rec = self.node.od["capture"]
        self._capture_delay_obj = capture_rec["delay"]
        self._capture_duration_obj = capture_rec["duration"]
        self._image_count_obj = capture_rec["num_of_images"]
        self._last_capture_time = capture_rec["last_capture_time"]
        self._save_obj = capture_rec["save_captures"]

        filter_rec = self.node.od["capture_filter"]
        self._filter_enable_obj = filter_rec["enable"]

        image_filter_rec = self.node.od["capture_filter"]
        self._lower_bound_obj = image_filter_rec["lower_bound"]
        self._lower_percentage_obj = image_filter_rec["lower_percentage"]
        self._upper_bound_obj = image_filter_rec["upper_bound"]
        self._upper_percentage_obj = image_filter_rec["upper_percentage"]

        self.node.add_sdo_callbacks("status", None, self.on_read_status, self.on_write_status)
        self.node.add_sdo_callbacks(
            "capture", "last_display_image", self._on_read_last_display_image, None
        )

        self._state = State.STANDBY

    def on_stop(self) -> None:
        """When service stops clear star tracking data."""

        self._attitude_i_obj.value = 0
        self._attitude_j_obj.value = 0
        self._attitude_k_obj.value = 0
        self._attitude_real_obj.value = 0
        self._attitude_known_obj.value = False
        self._time_stamp_obj.value = 0
        self._last_capture = None
        self._last_capture_time.value = 0
        self._state = State.OFF

    def _save_to_cache(self, file_keyword: str, data: np.ndarray) -> None:
        name = new_oresat_file(file_keyword, ext=".tiff")
        im = Image.fromarray(data)
        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir, name)
            im.save(path, format="tiff")
            self.node.fread_cache.add(path, consume=True)
        logger.info(f"saved new capture {name}")

    def _filter(self, img: np.ndarray) -> bool:
        if not self._filter_enable_obj.value:
            return True

        lit_threshold = self._lower_bound_obj.value
        dim_threshold = self._upper_bound_obj.value

        # If both bounds are ignored, return
        if not lit_threshold and not dim_threshold:
            return True

        # Check that enough pixels are bright enough
        if lit_threshold:
            lit_pixels = np.count_nonzero(img > lit_threshold)
            lit_percent = (lit_pixels / img.size) * 100
            if lit_percent < self._lower_percentage_obj.value:
                logger.debug("There are not enough bright pixels.")
                return False

        # Check that enough pixels are dim enough
        if dim_threshold:
            dim_pixels = np.count_nonzero(img < dim_threshold)
            dim_percent = (dim_pixels / img.size) * 100
            if dim_percent < self._upper_percentage_obj.value:
                logger.debug("There are not enough dark pixels.")
                return False

        return True

    def _capture_only_mode(self) -> None:
        """Use camera for some amount of time."""

        logger.debug("Entering capture only mode")
        img_count = 0
        start_timestamp = time()

        # Take images until either time runs out or image count has been reached
        while time() - start_timestamp < self._capture_duration_obj.value and (
            self._image_count_obj.value == 0 or img_count < self._image_count_obj.value
        ):
            ts = time()
            try:
                gray_img = self._camera.capture()
            except CameraError:
                self._state = State.ERROR
                logger.error("Camera capture failure")
                # logger.info(f"Changing status: {self._state.name} -> {State.STANDBY.name}")
                return

            logger.debug("Data successfully retreived from camera.")

            if not self._filter(gray_img):
                logger.debug("Capture did not pass filter.")
                continue

            self._last_capture_time.value = int(ts)
            self._last_capture = gray_img
            img_count += 1
            logger.debug(f"Image count: {img_count}")
            logger.debug(f"Last capture time: {self._last_capture_time.value}")

            if self._save_obj.value:
                self._save_to_cache("img", gray_img)
                logger.debug("Saved image to cache")

            self.sleep_ms(self._capture_delay_obj.value)

        if img_count == 0:
            logger.info("No images taken, check camera mode settings and filter")

        logger.info(f"Changing status: {self._state.name} -> {State.STANDBY.name}")
        self._state = State.STANDBY

    def _star_track(self) -> None:
        """Star track once."""

        # Take the image
        ts = time()
        try:
            # capture specifically the grayscale image
            gray_img = self._camera.capture()
        except CameraError as e:
            self._state = State.ERROR
            logger.error("Camera capture failure")
            logger.info(f"{e}")
            logger.info(f"changing status: {self._state.name} -> {State.STANDBY.name}")
            return

        logger.debug("Data successfully retreived from camera.")

        i, j, k, r = estimate(gray_img)
        if not isnan(i):
            logger.debug("Successfully performed attitude estimate")
            logger.debug(f"{i}, {j}, {k}, {r}")

            self._attitude_i_obj.value = i
            self._attitude_j_obj.value = j
            self._attitude_k_obj.value = k
            self._attitude_real_obj.value = r
            self._attitude_known_obj.value = True

            self._time_stamp_obj.value = int(ts)
            self._last_capture_time.value = int(ts)
            self._last_capture = gray_img

            # Send the star tracker data TPDOs
            self.node.send_tpdo(3)
            self.node.send_tpdo(4)
            self.node.send_tpdo(5)
        else:
            self._attitude_known_obj.value = False
            logger.warning("Attitude estimate was not successful!")

        # If the period is 0, star track once
        if self._capture_delay_obj.value == 0:
            logger.info(f"changing status: {self._state.name} -> {State.STANDBY.name}")
            self._state = State.STANDBY
        else:
            logger.debug(f"Sleeping for {self._capture_delay_obj.value} ms")
            self.sleep_ms(self._capture_delay_obj.value)

    def on_loop(self) -> None:
        if self._state == State.STAR_TRACK:
            self._star_track()
        elif self._state == State.CAPTURE_ONLY:
            self._capture_only_mode()
        else:
            self.sleep(0.1)

    def on_loop_error(self, error: Exception) -> None:
        if error is CameraError:
            logger.critical(error)
            self._state = State.ERROR
        elif error is ValueError:
            logger.error(error)
        else:
            logger.critical(f"Unkown error {error}")
        self._state = State.ERROR

    def on_read_status(self) -> int:
        """SDO read callback for star tracker status."""

        return self._state.value

    def on_write_status(self, value: int) -> None:
        """SDO write callback for star tracker status."""
        new_status = self._state

        try:
            new_status = State(value)
        except ValueError:
            logger.error(f"invalid state: {value}")
            return

        if new_status == self._state:
            return  # nothing to change

        if self._state == State.BOOT:
            logger.error("cannot transfer out of BOOT state by command")
            return

        if new_status not in STATE_TRANSISTIONS[self._state]:
            logger.error(f"invalid status change: {self._state.name} -> {new_status.name}")
            return

        # When entering low power status, turn on low power mode
        # if new_status == State.LOW_POWER and self._state != State.LOW_POWER:
        #    set_cpufreq_gov('powersave')
        #    # Turn off PRUs/sensor
        # When leaving power status, turn off low power mode
        # elif self._state == State.LOW_POWER and new_status != State.LOW_POWER:
        #    set_cpufreq_gov('performance')
        #    # Turn on PRUs/sensor

        logger.info(f"changing status: {self._state.name} -> {new_status.name}")
        self._state = new_status

    def _on_read_last_display_image(self) -> bytes:
        """SDO read callback for star tracker status."""

        logger.debug("Attempting to read captured image...")

        if self._last_capture is None:
            logger.debug("Last capture not found")
            return b""

        data = np.copy(self._last_capture)

        # downscale image
        img = Image.fromarray(data, mode="L")
        img.thumbnail((640, 480), Image.Resampling.LANCZOS)
        logger.debug("Successfully downscaled image to 640x480")

        buff = BytesIO()
        img.save(buff, format="PNG")
        logger.debug("Image saved to buffer")

        return buff.getvalue()
