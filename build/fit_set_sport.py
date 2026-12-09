"""Change the sport of a FIT file, e.g. a football match that Polar Flow → COROS
imported as Gym Cardio.

Polar writes sport = 0 (generic) in the session message; COROS's own football files
use sport = 7 (soccer) in the session and laps. Only the sport bytes and the file
CRC change. Import the result in COROS Training Hub (Import Data): COROS matches the
start time and replaces the existing activity in place (same labelId), so there's
no need to delete it first. Stdlib only:
    python3 fit_set_sport.py in.fit out.fit [--sport soccer]
"""

import argparse
import struct
from pathlib import Path

# FIT profile sport enum (subset)
SPORTS = {"generic": 0, "running": 1, "cycling": 2, "fitness_equipment": 4, "swimming": 5,
          "basketball": 6, "soccer": 7, "tennis": 8, "training": 10, "hiking": 17}
# global message number -> number of its sport field (sport, session, lap)
SPORT_FIELD = {12: 0, 18: 5, 19: 25}


def crc16(data: bytes, crc: int = 0) -> int:
    table = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    for b in data:
        for nib in (b & 0xF, b >> 4):
            tmp = table[crc & 0xF]
            crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ table[nib]
    return crc


def messages(data: bytes):
    """Yield (offset of the message content, global number, field defs [(num, size, offset)])."""
    pos = data[0]
    end = pos + struct.unpack("<I", data[4:8])[0]
    defs = {}
    while pos < end:
        h = data[pos]
        pos += 1
        if h & 0x80:  # compressed timestamp header: data message, local type in bits 5-6
            g, fields, size = defs[(h >> 5) & 0x3]
        elif h & 0x40:  # definition message
            arch = data[pos + 1]
            g = struct.unpack(">H" if arch else "<H", data[pos + 2:pos + 4])[0]
            p, off, fields = pos + 5, 0, []
            for _ in range(data[pos + 4]):
                fields.append((data[p], data[p + 1], off))
                off += data[p + 1]
                p += 3
            if h & 0x20:  # developer fields
                n = data[p]
                p += 1
                for _ in range(n):
                    off += data[p + 1]
                    p += 3
            defs[h & 0x0F] = (g, fields, off)
            pos = p
            continue
        else:
            g, fields, size = defs[h & 0x0F]
        yield pos, g, fields
        pos += size


def set_sport(data: bytes, sport: int) -> tuple[bytes, int]:
    out = bytearray(data)
    changed = 0
    for pos, g, fields in messages(data):
        for num, size, off in fields:
            if SPORT_FIELD.get(g) == num and size == 1:
                out[pos + off] = sport
                changed += 1
    end = data[0] + struct.unpack("<I", data[4:8])[0]
    struct.pack_into("<H", out, end, crc16(bytes(out[:end])))
    return bytes(out), changed


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--sport", default="soccer", help=f"one of {', '.join(SPORTS)} or a FIT sport number")
    a = ap.parse_args()
    sport = SPORTS[a.sport] if a.sport in SPORTS else int(a.sport)
    data = a.src.read_bytes()
    end = data[0] + struct.unpack("<I", data[4:8])[0]
    if struct.unpack("<H", data[end:end + 2])[0] != crc16(data[:end]):
        raise SystemExit(f"{a.src}: bad file CRC, not a valid FIT file?")
    out, changed = set_sport(data, sport)
    if not changed:
        raise SystemExit(f"{a.src}: no sport field found (session/lap/sport messages)")
    a.dst.write_bytes(out)
    print(f"{a.dst}: sport set to {sport} in {changed} field(s)")


if __name__ == "__main__":
    main()
