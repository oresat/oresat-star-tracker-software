#!/usr/bin/python3

from PIL import Image, ImageFilter, ImageEnhance
import numpy as np
from pathlib import Path
import os
import sys
import tty
import termios

capture_path = Path('/dev/prucam')
capture_path = Path('test_4000_192_9a92e7bc.bin')

def get_keystroke():
    fd = sys.stdin.fileno()
    original_settings = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        char = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, original_settings)
        print("Terminal has been restored.")
    return char


def print_img_as_ascii(img, discritization=4):
    small = img.resize((80, 20), Image.LANCZOS)
    grayscaledef=" .:-=+*#%@"
    os.system('cls' if os.name == 'nt' else 'clear')
    print("\r\033[H\033[K")
    sys.stdout.flush()
    output = ""
    for y in range(small.height):
        for x in range(small.width):
            # FIXME: black values are repeated discritization times
            output += grayscaledef[min(small.getpixel((x,y))//discritization, 8)]
        output += "\n\033[K"
    print(output)

def print_lap_histogram(img):
    img_lap = img.filter(ImageFilter.Kernel((3, 3), (-1, -1, -1, -1, 8, -1, -1, -1, -1), 1, 0))
    raw_hist = img.histogram()
    lap_hist = img_lap.histogram()
    bin_size = 32
    raw_hist_small = np.add.reduceat(raw_hist, list(range(0, 256, bin_size)))
    lap_hist_small = np.add.reduceat(lap_hist, list(range(0, 256, bin_size)))
    for idx,val in enumerate(lap_hist_small):
        print(f"{idx}\t{raw_hist_small[idx]}\t{lap_hist_small[idx]}")


if __name__ == "__main__":

    with open(capture_path, 'rb') as f:
        raw = np.frombuffer(f.read(960*1280), np.uint8).reshape(960,1280)
    
    # inital values
    base=128
    discr=4
    zout=1
    xs=1280/2
    ys=960/2
    xw=80
    yw=20
    cropped_on = False
    help_on = True

    while True:
        q0_raw, q25_raw, q50_raw, q75_raw, q100_raw = np.percentile(raw, [0, 25, 50, 75, 100])
        img = Image.fromarray(raw)
        # using Image.crop is just safer than accidentally indexing out of bounds
        roi_img = img.crop([xs-zout*xw/2, ys-zout*yw/2, xs+zout*xw/2, ys+zout*yw/2]) if cropped_on else img
        roi_arr = np.array(roi_img)
        # get the percentiles early
        q0, q25, q50, q75, q100 = np.percentile(roi_arr, [0, 25, 50, 75, 100])
        # subtract the base blackvalue from the image without doing uint8 overflow
        roi_arr[roi_arr < base] = base
        shifted_roi_arr = roi_arr - base
        print_img_as_ascii(Image.fromarray(shifted_roi_arr), discr)

        sys.stdout.flush()

        print("\033[KPress h to toggle help.")
        if help_on:
            print("\033[KUser guide:")
            print("\033[Kq to quit\tasdf: navigate the cropped image\tf: toggle full image")
            print("\033[Kz: zoom out or shrink (make smaller)\tx: zoom in or expand (make larger)")
            print("\033[Kc: narrow discritization range\tv: broaden discritization range")
            print("\033[Ke: -16 black level; r: -1 black level; t: +1 black level, y: +16 black level")
        print("\033[K\n\033[KStats:")
        print(f"\033[KFull quartiles: {q0_raw}, {q25_raw}, {q50_raw}, {q75_raw}, {q100_raw}")
        print(f"\033[KCrop quartiles: {q0}, {q25}, {q50}, {q75}, {q100}")

        print("\033[K\n\033[KInfo:")
        print(f"\033[KYour Pixel Range: {base+discr}, {base+discr*10},")
        print(f"\033[KCoords: {xs},{ys}; Cropped: {cropped_on}; Shrink: {zout}; Black Value: {base}; Discritization: {discr}")
        print("\033[K\n\033[K\n\033[K\n\033[K\n\033[K\n\033[K\n")
        recs = []
        if base+discr > q100:
            # if the black level is higher than the highest quartile, the screen is black
            recs.append("Lower the black level")
        if base+discr*10 < q0:
            # if the upper rendered range is lower than the lowest quartile. the screen is white
            recs.append("Increase the black level or discritization")

        # TODO: add recommendation for contrast (too high vs too low)

        print(f"\033[K\nRecommendations:")
        print("\n".join(["\t" + rec for rec in recs]))

        key = get_keystroke()
        sys.stdout.flush()
        if key == "h":
            help_on = not help_on
        if key == "a":
            xs -= xw/2
        if key == "w":
            ys -= yw/2
        if key == "d":
            xs += xw/2
        if key == "s":
            ys += yw/2
        if key == "z":
            # zoom out
            zout += 1
        if key == "x":
            # zoom in
            zout -= 1
            if zout < 1:
                zout = 1
        if key == "e":
            base -= 16
            if base < 0:
                base = 0
        if key == "r":
            base -= 1
            if base < 0:
              base = 0
        if key == "t":
            base += 1
            if base > 255:
                base = 255
        if key == "y":
            base += 16
            if base > 255:
                base = 255
        if key == "f":
            # toggle full image
            cropped_on = not cropped_on
        if key == "c":
            # narrow discritization range
            discr -= 1
            if discr < 1:
                discr = 1
        if key == "v":
            # broaden discritization range
            discr += 1
        if key == "n":
            with open(capture_path, 'rb') as f:
                raw = np.frombuffer(f.read(960*1280), np.uint8).reshape(960,1280)
        if key == 'q':
            print('exiting')
            break


