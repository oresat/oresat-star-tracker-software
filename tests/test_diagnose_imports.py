import importlib
import pkgutil


def test_module_attributes_printout() -> None:
    print("Importing oresat_star_tracker module...")
    package = importlib.import_module("oresat_star_tracker")
    print("Iterating over module imports...")
    for item in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        print("\t", item.name)


def test_camera_attributes_printout() -> None:
    import oresat_star_tracker.camera

    print("Listing oresat_star_tracker.camera attributes...")
    for item in dir(oresat_star_tracker.camera):
        print("\t", item)


def test_service_attributes_printout() -> None:
    import oresat_star_tracker.star_tracker_service

    print("Listing oresat_star_tracker.star_tracker_service attributes...")

    for item in dir(oresat_star_tracker.star_tracker_service):
        print("\t", item)


if __name__ == "__main__":
    test_module_attributes_printout()
    test_camera_attributes_printout()
    test_service_attributes_printout()
