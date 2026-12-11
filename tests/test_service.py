from collections.abc import Generator
from pathlib import Path

import pytest
from olaf import CanNetwork, Node
from oresat_configs import Mission, OreSatConfig

from oresat_star_tracker.camera import CameraError
from oresat_star_tracker.star_tracker_service import StarTrackerService


@pytest.fixture
def st_service() -> Generator[StarTrackerService]:
    # node
    config = OreSatConfig(Mission.default())
    od = config.od_db["star_tracker_1"]
    network = CanNetwork("virtual", "vcan0")
    node = Node(network, od)
    node._setup_node()
    node._destroy_node()

    # make service...
    service = StarTrackerService(mock_camera=True)
    service._event.set()
    service.start(node)
    yield service
    service.stop()


@pytest.fixture
def st_service_bad_cam(st_service: StarTrackerService) -> StarTrackerService:
    st_service._camera.cap_dev = Path("invalid")
    return st_service


def test_service_capture_only_mode(st_service: StarTrackerService) -> None:
    st_service._capture_only_mode()


def test_service_capture_only_mode_failure(st_service_bad_cam: StarTrackerService) -> None:
    """Tests that a bad camera capture is reported."""
    with pytest.raises(CameraError):
        st_service_bad_cam._capture_only_mode()


def test_service_star_track_mode(st_service: StarTrackerService) -> None:
    st_service._star_track()


def test_service_star_track_mode_failure(st_service_bad_cam: StarTrackerService) -> None:
    """Tests that a bad camera capture is reported."""
    with pytest.raises(CameraError):
        st_service_bad_cam._star_track()
