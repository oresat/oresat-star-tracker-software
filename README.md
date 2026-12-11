# OreSat Star Tracker Software

Like all OreSat software projects it is built using OLAF (OreSat Linux App
Framework), which it built ontop of [CANopen for Python]. See the
[oresat-olaf repo] for more info about OLAF.

Algorithmic solving implemented with University of Washington HuskySat's [LOST]
star tracker program.

**NOTE:** The prucam-ar013x kernel module is required to use the camera and
will only work on the custom OreSat Star Tracker board. See the
[oresat-prucam-ar013x repo] for more info.

## Quickstart

Make sure that you have cloned the lost package as a submodule and can compile it (use `git clone --recursive`).

If you have already cloned this repository, install submodules with
```bash
git submodule update --init --recursive
```

Compile the lost executable. The following modules are needed
```
$ sudo apt install libcairo2-dev libeigen3-dev groff xxd
```


Install Python dependenies

```bash
$ pip3 install -e . --group dev
```

Make a virtual CAN bus

```bash
$ sudo ip link add dev vcan0 type vcan
$ sudo ip link set vcan0 up
```

Run the Star Tracker app

```bash
$ python3 -m oresat_star_tracker
```

Can select the CAN bus to use (`vcan0`, `can0`, etc) with the `-b BUS` arg.

Can mock hardware by using the `-m HARDWARE` flag.

- The`-m all` flag can be used to mock all hardware (CAN bus is always
required).
- The `-m camera` flag would only mock camera.

See other options with `-h` flag.

A basic [Flask]-based website for development and integration can be found at
`http://localhost:8000` when the software is running.

## Unit Test

Run the unit tests

```bash
$ python3 -m unittest
```

## Cross Compiling

Since this project builds the LOST dependency natively the project is not
platform independent like many other Python projects. We use `cibuildwheel` to
automatically build on supported platforms. Run (this may take 20 minutes):

```bash
cibuildwheel
```

[LOST]: https://github.com/UWCubeSat/lost
[Flask]: https://flask.palletsprojects.com/en/latest/
[oresat-olaf repo]: https://github.com/oresat/oresat-olaf
[CANopen for Python]: https://github.com/christiansandberg/canopen
[oresat-prucam-ar013x repo]: https://github.com/oresat/oresat-prucam-ar013x
