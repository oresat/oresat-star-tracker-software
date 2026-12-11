"""Star Tracker App"""

from importlib.metadata import version
from importlib.resources import as_file, files

from olaf import app, olaf_run, olaf_setup, render_olaf_template, rest_api

from .star_tracker_service import StarTrackerService


@rest_api.app.route("/star-tracker")
def star_tracker_template() -> str:
    """Render the star tracker web page."""
    return render_olaf_template("star_tracker.html", name="Star Tracker")


def main() -> None:
    """Star Tracker OLAF app main."""
    args, _ = olaf_setup("star_tracker_1")
    mock_args = [i.lower() for i in args.mock_hw]
    mock_camera = "camera" in mock_args or "all" in mock_args

    app.od["versions"]["sw_version"].value = version("oresat_star_tracker")  # type: ignore[index]

    app.add_service(StarTrackerService(mock_camera))

    with as_file(files("oresat_star_tracker.templates").joinpath("star_tracker.html")) as template:
        rest_api.add_template(str(template))

    olaf_run()


if __name__ == "__main__":
    main()
