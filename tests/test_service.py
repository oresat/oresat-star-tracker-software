from collections.abc import Generator
from pathlib import Path
from threading import Thread
from time import sleep, time

import pytest
from canopen import LocalNode
from canopen.sdo import SdoRecord, SdoVariable
from olaf import CanNetwork, Node
from oresat_configs import OreSatConfig

from oresat_star_tracker.star_tracker_service import StarTrackerService, State


@pytest.fixture
def st_service() -> Generator[StarTrackerService]:
    od = OreSatConfig().od_db["star_tracker_1"]
    network = CanNetwork("virtual", "vcan0")
    node = Node(network, od)
    service = StarTrackerService(mock_camera=True)
    service.start(node)
    node_thread = Thread(target=node.run)
    node_thread.start()
    assert isinstance(node._node.sdo["status"], SdoVariable)
    assert node._node.sdo["status"].phys == State.STANDBY.value  # noqa: SLF001
    yield service
    service.stop()
    node.stop()
    # FIXME: due to the way OLAF makes the network notifier, the node takes exactly one second
    # to shutdown for no particular reason. Fix in upstream OLAF.
    node_thread.join()


@pytest.fixture
def node(st_service: StarTrackerService) -> LocalNode:
    return st_service.node._node  # noqa: SLF001


@pytest.fixture
def bad_cam_node(st_service: StarTrackerService) -> LocalNode:
    st_service._camera.cap_dev = Path("invalid")  # noqa: SLF001
    return st_service.node._node  # noqa: SLF001


def wait_until_done(node: LocalNode, state: State) -> None:
    assert isinstance(node.sdo["status"], SdoVariable)
    node.sdo["status"].phys = state.value
    sleep(0.01)
    while node.sdo["status"].phys == state.value:
        sleep(0.01)


def test_capture_only_mode(node: LocalNode) -> None:
    start = time()
    assert isinstance(node.sdo["capture"], SdoRecord)
    assert isinstance(node.sdo["capture_filter"], SdoRecord)
    assert isinstance(node.sdo["orientation"], SdoRecord)
    assert isinstance(node.sdo["status"], SdoVariable)

    node.sdo["capture"]["save_captures"].phys = False
    node.sdo["capture_filter"]["enable"].phys = False
    wait_until_done(node, State.CAPTURE_ONLY)
    last_capture_time = node.sdo["capture"]["last_capture_time"].phys
    assert isinstance(last_capture_time, int) and last_capture_time >= int(start)
    assert node.sdo["capture"]["images_captured"].phys == 1
    image = node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) > 300_000
    assert not node.sdo["orientation"]["attitude_known"].phys
    assert node.sdo["status"].phys == State.STANDBY.value


def test_capture_filter(node: LocalNode) -> None:
    start = time()
    assert isinstance(node.sdo["capture"], SdoRecord)
    assert isinstance(node.sdo["capture_filter"], SdoRecord)
    assert isinstance(node.sdo["orientation"], SdoRecord)
    assert isinstance(node.sdo["status"], SdoVariable)

    node.sdo["capture"]["save_captures"].phys = False
    node.sdo["capture_filter"]["enable"].phys = True
    node.sdo["capture_filter"]["lower_bound"].phys = 5
    node.sdo["capture_filter"]["lower_percentage"].phys = 5
    node.sdo["capture_filter"]["upper_bound"].phys = 250
    node.sdo["capture_filter"]["upper_percentage"].phys = 95
    wait_until_done(node, State.CAPTURE_ONLY)
    last_capture_time = node.sdo["capture"]["last_capture_time"].phys
    assert isinstance(last_capture_time, int) and last_capture_time >= int(start)
    assert node.sdo["capture"]["images_captured"].phys == 1
    image = node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) > 300_000
    assert not node.sdo["orientation"]["attitude_known"].phys
    assert node.sdo["status"].phys == State.STANDBY.value


def test_capture_filter_reject(node: LocalNode) -> None:
    assert isinstance(node.sdo["capture"], SdoRecord)
    assert isinstance(node.sdo["capture_filter"], SdoRecord)
    assert isinstance(node.sdo["orientation"], SdoRecord)
    assert isinstance(node.sdo["status"], SdoVariable)

    node.sdo["capture"]["save_captures"].phys = False
    node.sdo["capture_filter"]["enable"].phys = True
    node.sdo["capture_filter"]["lower_bound"].phys = 255
    node.sdo["capture_filter"]["lower_percentage"].phys = 99
    node.sdo["capture_filter"]["upper_bound"].phys = 1
    node.sdo["capture_filter"]["upper_percentage"].phys = 99
    wait_until_done(node, State.CAPTURE_ONLY)
    assert node.sdo["capture"]["last_capture_time"].phys == 0
    assert node.sdo["capture"]["images_captured"].phys == 0
    image = node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) == 0
    assert not node.sdo["orientation"]["attitude_known"].phys
    assert node.sdo["status"].phys == State.STANDBY.value


def test_capture_only_mode_failure(bad_cam_node: LocalNode) -> None:
    """Tests that a bad camera capture is reported."""
    assert isinstance(bad_cam_node.sdo["capture"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["capture_filter"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["orientation"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["status"], SdoVariable)

    wait_until_done(bad_cam_node, State.CAPTURE_ONLY)
    assert bad_cam_node.sdo["capture"]["last_capture_time"].phys == 0
    assert bad_cam_node.sdo["capture"]["images_captured"].phys == 0
    image = bad_cam_node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) == 0
    assert not bad_cam_node.sdo["orientation"]["attitude_known"].phys
    assert bad_cam_node.sdo["status"].phys == State.ERROR.value


def test_star_track_mode(node: LocalNode) -> None:
    start = time()
    assert isinstance(node.sdo["capture"], SdoRecord)
    assert isinstance(node.sdo["capture_filter"], SdoRecord)
    assert isinstance(node.sdo["orientation"], SdoRecord)
    assert isinstance(node.sdo["status"], SdoVariable)

    node.sdo["capture"]["delay"].phys = 0
    wait_until_done(node, State.STAR_TRACK)
    last_capture_time = node.sdo["capture"]["last_capture_time"].phys
    assert isinstance(last_capture_time, int) and last_capture_time >= int(start)
    assert node.sdo["capture"]["images_captured"].phys == 1
    image = node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) > 300_000
    assert node.sdo["orientation"]["attitude_i"].phys == 0.4927622675895691
    assert node.sdo["orientation"]["attitude_j"].phys == 0.7644238471984863
    assert node.sdo["orientation"]["attitude_k"].phys == -0.2401135265827179
    assert node.sdo["orientation"]["attitude_real"].phys == 0.33939218521118164
    assert node.sdo["orientation"]["attitude_known"].phys
    time_since_midnight = node.sdo["orientation"]["time_since_midnight"].phys
    assert isinstance(time_since_midnight, int) and time_since_midnight >= int(start)
    assert node.sdo["status"].phys == State.STANDBY.value


def test_star_track_mode_failure(bad_cam_node: LocalNode) -> None:
    """Tests that a bad camera capture is reported."""
    assert isinstance(bad_cam_node.sdo["capture"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["capture_filter"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["orientation"], SdoRecord)
    assert isinstance(bad_cam_node.sdo["status"], SdoVariable)

    wait_until_done(bad_cam_node, State.STAR_TRACK)
    assert bad_cam_node.sdo["capture"]["last_capture_time"].phys == 0
    assert bad_cam_node.sdo["capture"]["images_captured"].phys == 0
    image = bad_cam_node.sdo["capture"]["last_display_image"].phys
    assert isinstance(image, bytes) and len(image) == 0
    assert not bad_cam_node.sdo["orientation"]["attitude_known"].phys
    assert bad_cam_node.sdo["status"].phys == State.ERROR.value
