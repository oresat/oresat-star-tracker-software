def test_module_attributes_printout() -> None:
    import oresat_star_tracker

    print("Listing oresat_star_tracker attributes")
    print(dir(oresat_star_tracker))


def test_camera_attributes_printout() -> None:
    import oresat_star_tracker.camera

    print("Listing oresat_star_tracker.camera attributes")
    print(dir(oresat_star_tracker.camera))


def test_service_attributes_printout() -> None:
    import oresat_star_tracker.star_tracker_service

    print("Listing oresat_star_tracker.star_tracker_service attributes")
    print(dir(oresat_star_tracker.star_tracker_service))


if __name__ == "__main__":
    test_module_attributes_printout()
    test_camera_attributes_printout()
    test_service_attributes_printout()
