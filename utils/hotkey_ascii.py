#!/usr/bin/python3

from PIL import Image, ImageFilter, ImageEnhance
import numpy as np
from pathlib import Path
import sys
import tty
import termios

capture_path = Path('/dev/prucam')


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


def print_img_as_ascii(img, binning=4):
    small = img.resize((80, 30), Image.LANCZOS)
    grayscaledef=" .:-=+*#%@@@@"
    print("\r\033[H\033[K")
    sys.stdout.flush()
    output = "\033[Ka\nb\nc\nd\ne\nf\n"
    for y in range(small.height):
        for x in range(small.width):
            output += grayscaledef[min(small.getpixel((x,y))//binning, 8)]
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
    binning=4
    xs=1280/2
    ys=960/2
    xw=80
    yw=30
    cropped_on = True

    while True:
        post = np.array(raw)
        post[raw < base] = base
        img = Image.fromarray(post - base)
        if cropped_on:
            cropped = img.crop((xs-xw/2, ys-yw/2, xs+xw/2, ys+yw/2))
            print_img_as_ascii(cropped, binning)
        else:
            print_img_as_ascii(img, binning)

        print("\033[KUser guide:")
        print("\033[K\tq to quit\t\tasdf to navigate (half window shift)")
        print("\033[K\tf to toggle full image\tc to view cropped image")
        print("\033[K\te to make image brighter\tr to make image darker")
        print("\033[K\nInfo:")
        print(f"\033[Kx: {xs}\ty: {ys}\tCropped: {cropped_on}\tBlack Value: {base}")

        key = get_keystroke()
        sys.stdout.flush()
        if key == "a":
            xs -= xw/2
        if key == "w":
            ys -= yw/2
        if key == "d":
            xs += xw/2
        if key == "s":
            ys += yw/2
        if key == "z":
            binning -= 1
            if binning < 1:
                binning = 1
        if key == "x":
            binning += 1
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
            cropped_on = False
        if key == "c":
            cropped_on = True
        if key == "n":
            with open(capture_path, 'rb') as f:
                raw = np.frombuffer(f.read(960*1280), np.uint8).reshape(960,1280)
        if key == 'q':
            print('exiting')
            break


