"""Скопіювати ілюстрації першої фази і синтезувати власні аудіо та прозорий шар."""

from array import array
from math import exp, hypot, pi, sin
from pathlib import Path
import shutil
import struct
import wave
import zlib


HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
SOURCE = HERE.parents[1] / "media/output/studio"
RATE = 24000


def sound(path, duration, sample):
    if path.exists():
        return
    pcm = array("h", (round(32767 * sample(index / RATE)) for index in range(round(duration * RATE))))
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        file.writeframes(pcm.tobytes())


def music(time):
    length = 2.125
    roots = (130.81, 110.00, 82.41, 98.00, 130.81, 110.00, 82.41, 98.00)
    chord = int(time / length)
    local = time % length
    root = roots[chord]
    pad = sum(sin(2 * pi * root * interval * time) for interval in (1, 1.5, 2)) / 3
    envelope = min(1, local / .36, (length - local) / .45)
    note = (2, 3, 4, 3)[int(local * 2) % 4]
    beat = local % .5
    arp = sin(2 * pi * root * note * beat) * exp(-beat * 8) * min(1.0, beat * 130)
    return .19 * pad * envelope + .11 * arp


def chime(time):
    return (sin(2 * pi * 659.25 * time) + .7 * sin(2 * pi * 987.77 * time)) * (
        .19 * min(1, time / .03) * exp(-time * 5)
    )


def glints(path):
    if path.exists():
        return
    size = 320
    points = ((61, 220, 35), (261, 64, 18), (273, 247, 23), (148, 128, 10))
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            intensity = max(exp(-4 * hypot(x - px, y - py) / radius) for px, py, radius in points)
            raw.extend((126, 240, 232, round(210 * intensity)))

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                     chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    for original, alias in (("full-body-character_00001_.png", "robot.png"),
                            ("character-pose_00001_.png", "robot-pose.png"),
                            ("multi-reference-edit_00002_.png", "robot-display.png")):
        if not (ASSETS / alias).exists():
            shutil.copyfile(SOURCE / original, ASSETS / alias)
    sound(ASSETS / "music.wav", 17, music)
    sound(ASSETS / "chime.wav", 1.2, chime)
    glints(ASSETS / "glints.png")
