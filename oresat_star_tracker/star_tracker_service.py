"""Star Tracker service"""

from enum import Enum
from io import BytesIO
from math import isnan
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Condition
from time import time

import numpy as np
import numpy.typing as npt
from canopen.objectdictionary import ODRecord
from olaf import Node, Service, logger, new_oresat_file
from PIL import Image

from ._lost_core import estimate
from .camera import Camera, MockCamera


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
"""Valid state transistions."""

# FIXME: Implement LOW_POWER state
# When entering low power state, turn on low power mode
# if new_state == State.LOW_POWER and self._state != State.LOW_POWER:
#    set_cpufreq_gov('powersave')
#    # Turn off PRUs/sensor
# When leaving low power state, turn off low power mode
# elif self._state == State.LOW_POWER and new_state != State.LOW_POWER:
#    set_cpufreq_gov('performance')
#    # Turn on PRUs/sensor


class StarTrackerService(Service):
    """Star Tracker service."""

    node: Node

    def __init__(self, mock_camera: bool) -> None:
        super().__init__()
        self.cond = Condition()
        self._commanded_state: State | None = None
        self._state = State.BOOT
        self._mock_camera = mock_camera
        self._last_capture: npt.NDArray[np.uint8] | None = None

    def on_start(self) -> None:
        """Save references to OD"""
        # TODO: determine if the camera should be a color camera.
        # Initializing the camera may throw an exception so it's done here in on_start to not
        # bring down the rest of olaf.
        if not self._mock_camera:
            self._camera = Camera()
        else:
            self._camera = MockCamera()

        orientation_rec = self.node.od["orientation"]
        assert isinstance(orientation_rec, ODRecord)  # noqa: S101
        self._attitude_i_obj = orientation_rec["attitude_i"]
        self._attitude_j_obj = orientation_rec["attitude_j"]
        self._attitude_k_obj = orientation_rec["attitude_k"]
        self._attitude_real_obj = orientation_rec["attitude_real"]
        self._attitude_known_obj = orientation_rec["attitude_known"]
        self._time_stamp_obj = orientation_rec["time_since_midnight"]

        capture_rec = self.node.od["capture"]
        assert isinstance(capture_rec, ODRecord)  # noqa: S101
        self._capture_delay_obj = capture_rec["delay"]
        self._capture_duration_obj = capture_rec["duration"]
        self._image_count_obj = capture_rec["num_of_images"]
        self._images_captured_obj = capture_rec["images_captured"]
        self._last_capture_time = capture_rec["last_capture_time"]
        self._save_obj = capture_rec["save_captures"]

        filter_rec = self.node.od["capture_filter"]
        assert isinstance(filter_rec, ODRecord)  # noqa: S101
        self._filter_enable_obj = filter_rec["enable"]
        self._lower_bound_obj = filter_rec["lower_bound"]
        self._lower_percentage_obj = filter_rec["lower_percentage"]
        self._upper_bound_obj = filter_rec["upper_bound"]
        self._upper_percentage_obj = filter_rec["upper_percentage"]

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
        self._images_captured_obj.value = 0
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
        lit_percentage = self._lower_percentage_obj.value
        dim_threshold = self._upper_bound_obj.value
        dim_percentage = self._upper_percentage_obj.value

        # If both bounds are ignored, return
        if not lit_threshold and not dim_threshold:
            return True

        # Check that enough pixels are bright enough
        if lit_threshold and lit_percentage is not None:
            lit_pixels = np.count_nonzero(img > lit_threshold)
            lit_percent = (lit_pixels / img.size) * 100
            if lit_percent < lit_percentage:
                logger.debug("There are not enough bright pixels.")
                return False

        # Check that enough pixels are dim enough
        if dim_threshold and dim_percentage is not None:
            dim_pixels = np.count_nonzero(img < dim_threshold)
            dim_percent = (dim_pixels / img.size) * 100
            if dim_percent < dim_percentage:
                logger.debug("There are not enough dark pixels.")
                return False

        return True

    def _capture_only_mode(self) -> State:
        """Use camera for some amount of time."""
        logger.debug("Entering capture only mode")

        duration = self._capture_duration_obj.value
        delay = self._capture_delay_obj.value
        count = self._image_count_obj.value
        if duration is None or delay is None or count is None:
            logger.warning("Invalid capture config")
            return State.ERROR

        if duration <= 0 or count <= 0:
            return State.STANDBY

        ts = time()
        gray_img = self._camera.capture()
        logger.debug("Data successfully retreived from camera.")
        self._image_count_obj.value = max(0, count - 1)

        if not self._filter(gray_img):
            logger.debug("Capture did not pass filter.")
            return State.CAPTURE_ONLY

        # TODO: change to milliseconds since the process is faster now
        self._last_capture_time.value = int(ts)
        self._last_capture = gray_img
        logger.debug(f"Last capture time: {self._last_capture_time.value}, {count - 1} left")

        if self._save_obj.value:
            self._save_to_cache("img", gray_img)
            logger.debug("Saved image to cache")

        captured = self._images_captured_obj.value  # Could be None so += doesn't work
        self._images_captured_obj.value = captured + 1 if captured else 1
        self._capture_duration_obj.value = max(0, int(duration - delay / 1000))
        # TODO: should the number of captures increases with each capture? 
        # or should it only be for attitude determination?
        return State.CAPTURE_ONLY

    def _star_track(self) -> State:
        """Star track once."""

        ts = time()
        gray_img = self._camera.capture()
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

        # TODO: should the number of captured images only be for star tracking?
        # or should the count increase when in caputure-only mode?
        # this may warrant a variable name change in the OD
        captured = self._images_captured_obj.value  # Could be None so += doesn't work
        self._images_captured_obj.value = captured + 1 if captured else 1
        # If the period is 0 or None, star track once
        if not self._capture_delay_obj.value:
            return State.STANDBY
        return State.STAR_TRACK

    def cancel(self) -> None:
        super().cancel()
        with self.cond:
            self.cond.notify()

    def on_stop_before(self) -> None:
        with self.cond:
            self.cond.notify()

    def on_loop(self) -> None:
        start = time()
        # Take actions - Track or capture.
        if self._state == State.STAR_TRACK:
            new_state = self._star_track()
        elif self._state == State.CAPTURE_ONLY:
            new_state = self._capture_only_mode()
        else:
            new_state = self._state

        # Block until:
        # - Until a new SDO commanded state is received
        # - The remaining capture delay duration if still tracking or capturing
        # - Otherwise indefinitely
        delay = self._capture_delay_obj.value
        with self.cond:
            while not self._event.is_set() and self._commanded_state is None:
                logger.debug(f"Event: {self._event.is_set()}, State: {self._commanded_state}")
                if self._state in (State.STAR_TRACK, State.CAPTURE_ONLY) and delay is not None:
                    duration = max(0, (delay / 1000 + start) - time())
                    logger.debug(f"Sleeping for {duration}s (delay: {delay}ms)")
                else:
                    duration = None
                    logger.debug("Sleeping indefinitely")

                if not self.cond.wait(timeout=duration):
                    break

            if self._commanded_state is not None:
                new_state = self._commanded_state
                self._commanded_state = None

        # If the state has changed, update the state.
        if new_state != self._state:
            if new_state not in STATE_TRANSISTIONS[self._state]:
                logger.error(f"invalid state change: {self._state.name} -> {new_state.name}")
            else:
                logger.info(f"changing state: {self._state.name} -> {new_state.name}")
            self._state = new_state

    def on_loop_error(self, error: Exception) -> None:
        logger.critical(f"Unkown error {error}")
        logger.info(f"changing state: {self._state.name} -> {State.ERROR.name}")
        self._state = State.ERROR

    def on_read_status(self) -> int:
        """SDO read callback for star tracker state."""
        return self._state.value

    def on_write_status(self, value: int) -> None:
        """SDO write callback for star tracker state."""
        try:
            new_state = State(value)
        except ValueError:
            logger.error(f"invalid state: {value}")
            return

        with self.cond:
            self._commanded_state = new_state
            self.cond.notify()

    def _on_read_last_display_image(self) -> bytes:
        """SDO read callback for the most recent camera image."""
        logger.debug("Attempting to read captured image...")

        if self._last_capture is None:
            logger.debug("Last capture not found")
            return b""

        data = np.copy(self._last_capture)

        img = Image.fromarray(data, mode="L")

        buff = BytesIO()
        img.save(buff, format="PNG")
        logger.debug("Image saved to buffer")

        return buff.getvalue()
