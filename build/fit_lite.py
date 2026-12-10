"""Minimal FIT decoder: `record` messages (global 20) and strength `set` messages (global 225), only the
fields the sports pages need. Pure stdlib, so the pipeline has no external dependency.

read_records → rows of (unix_ts, distance_m, heart_rate, altitude_m, lat_semicircles, long_semicircles).
read_sets → strength sets in order (COROS, Garmin): {start, end (unix), duration (s), active, reps, kg, category,
exercise (FIT exercise_category and its exercise number, None when the watch didn't set them)}; rest periods are
sets with active = False.
read_laps → the watch's laps in order (lap button, auto-lap or a structured workout's steps): {start (unix), elapsed (s),
timer (s), dist (m), avg_hr, max_hr, intensity (0 active, 1 rest, 2 warm-up, 3 cool-down, 4 recovery, … or None)}.
read_session → the activity's summary (the first session message): {sport, sub_sport (FIT codes: 1 running, 2
cycling, 5 swimming…; running sub-sports 1 treadmill, 3 trail…), start (unix), elapsed, timer (s), dist (m), ascent
(m), avg_hr, max_hr}, or None.
"""

import struct

FIT_EPOCH = 631065600  # 1989-12-31T00:00:00Z

# base type id (low 5 bits) -> (struct code, invalid value)
BASE_TYPES = {
    0x00: ("B", 0xFF), 0x01: ("b", 0x7F), 0x02: ("B", 0xFF),
    0x03: ("h", 0x7FFF), 0x04: ("H", 0xFFFF), 0x05: ("i", 0x7FFFFFFF),
    0x06: ("I", 0xFFFFFFFF), 0x08: ("f", None), 0x09: ("d", None),
    0x0A: ("B", 0x00), 0x0B: ("H", 0x0000), 0x0C: ("I", 0x00000000),
    0x0D: ("B", 0xFF), 0x0E: ("q", 0x7FFFFFFFFFFFFFFF),
    0x0F: ("Q", 0xFFFFFFFFFFFFFFFF), 0x10: ("Q", 0x0000000000000000),
}

RECORD = 20
F_TIMESTAMP, F_LAT, F_LONG, F_ALT, F_HR, F_DIST, F_ENH_ALT = 253, 0, 1, 2, 3, 5, 78
SET = 225
S_END, S_DUR, S_REPS, S_WEIGHT, S_TYPE, S_START = 254, 0, 3, 4, 5, 6  # weight scale 16, duration scale 1000
S_CAT, S_SUB = 7, 8  # exercise category and the exercise within it (FIT profile enums; arrays: the first is read)
LAP = 19
L_START, L_ELAPSED, L_TIMER, L_DIST, L_AVG_HR, L_MAX_HR, L_INTENSITY = 2, 7, 8, 9, 15, 16, 23  # times scale 1000, dist 100
LAP_FIELDS = (L_START, L_ELAPSED, L_TIMER, L_DIST, L_AVG_HR, L_MAX_HR, L_INTENSITY)
SESSION = 18
SS_START, SS_SPORT, SS_SUB, SS_ELAPSED, SS_TIMER, SS_DIST, SS_AVG_HR, SS_MAX_HR, SS_ASCENT = 2, 5, 6, 7, 8, 9, 16, 17, 22
SESSION_FIELDS = (SS_START, SS_SPORT, SS_SUB, SS_ELAPSED, SS_TIMER, SS_DIST, SS_AVG_HR, SS_MAX_HR, SS_ASCENT)


def _value(raw: bytes, base: int, big_endian: bool):
    code, invalid = BASE_TYPES.get(base & 0x1F, (None, None))
    if code is None:
        return None
    size = struct.calcsize(code)
    if len(raw) < size:
        return None
    (v,) = struct.unpack((">" if big_endian else "<") + code, raw[:size])
    return None if v == invalid else v


def read_records(data: bytes) -> list[tuple]:
    return _read(data)[0]


def read_sets(data: bytes) -> list[dict]:
    return _read(data)[1]


def read_laps(data: bytes) -> list[dict]:
    return _read(data)[2]


def read_session(data: bytes) -> dict | None:
    return _read(data)[3]


def _read(data: bytes):
    header_size = data[0]
    data_size = struct.unpack("<I", data[4:8])[0]
    pos, end = header_size, min(header_size + data_size, len(data))
    defs = {}
    last_ts = None
    rows, sets, laps, session = [], [], [], None

    while pos < end:
        header = data[pos]
        pos += 1

        if header & 0x80:  # compressed timestamp header
            local = (header >> 5) & 0x03
            offset = header & 0x1F
            if last_ts is not None:
                ts = (last_ts & ~0x1F) + offset
                if offset < (last_ts & 0x1F):
                    ts += 0x20
                last_ts = ts
            compressed_ts = last_ts
        else:
            local = header & 0x0F
            compressed_ts = None
            if header & 0x40:  # definition message
                big_endian = data[pos + 1] == 1
                gnum = struct.unpack(">H" if big_endian else "<H", data[pos + 2:pos + 4])[0]
                nfields = data[pos + 4]
                pos += 5
                fields = []
                for _ in range(nfields):
                    fields.append((data[pos], data[pos + 1], data[pos + 2]))
                    pos += 3
                dev_size = 0
                if header & 0x20:
                    ndev = data[pos]
                    pos += 1
                    for _ in range(ndev):
                        dev_size += data[pos + 1]
                        pos += 3
                defs[local] = (gnum, big_endian, fields, dev_size)
                continue

        gnum, big_endian, fields, dev_size = defs[local]
        values = {}
        for num, size, base in fields:
            if gnum == RECORD and num in (F_TIMESTAMP, F_LAT, F_LONG, F_ALT, F_HR, F_DIST, F_ENH_ALT):
                values[num] = _value(data[pos:pos + size], base, big_endian)
            elif gnum == SET and num in (S_END, S_DUR, S_REPS, S_WEIGHT, S_TYPE, S_START, S_CAT, S_SUB):
                values[num] = _value(data[pos:pos + size], base, big_endian)
            elif gnum == LAP and num in LAP_FIELDS:
                values[num] = _value(data[pos:pos + size], base, big_endian)
            elif gnum == SESSION and num in SESSION_FIELDS:
                values[num] = _value(data[pos:pos + size], base, big_endian)
            elif num == F_TIMESTAMP:
                values[num] = _value(data[pos:pos + size], base, big_endian)
            pos += size
        pos += dev_size

        if gnum == SET:  # its field 254 is the set's end time, not a record timestamp
            if values.get(S_START) is not None and values.get(S_DUR) is not None:
                start = values[S_START] + FIT_EPOCH
                sets.append({"start": start, "end": start + values[S_DUR] / 1000, "duration": values[S_DUR] / 1000,
                             "active": values.get(S_TYPE) == 1, "reps": values.get(S_REPS),
                             "kg": values[S_WEIGHT] / 16 if values.get(S_WEIGHT) is not None else None,
                             "category": values.get(S_CAT), "exercise": values.get(S_SUB)})
            continue
        if values.get(F_TIMESTAMP) is not None:
            last_ts = values[F_TIMESTAMP]
        if gnum == SESSION:
            if session is None and values.get(SS_SPORT) is not None:
                ms = lambda k: values[k] / 1000 if values.get(k) is not None else None
                session = {"sport": values[SS_SPORT], "sub_sport": values.get(SS_SUB),
                           "start": values[SS_START] + FIT_EPOCH if values.get(SS_START) is not None else None,
                           "elapsed": ms(SS_ELAPSED), "timer": ms(SS_TIMER),
                           "dist": values[SS_DIST] / 100 if values.get(SS_DIST) is not None else None,
                           "ascent": values.get(SS_ASCENT), "avg_hr": values.get(SS_AVG_HR), "max_hr": values.get(SS_MAX_HR)}
            continue
        if gnum == LAP:
            if values.get(L_START) is not None and values.get(L_ELAPSED) is not None:
                ms = lambda k: values[k] / 1000 if values.get(k) is not None else None
                laps.append({"start": values[L_START] + FIT_EPOCH, "elapsed": ms(L_ELAPSED), "timer": ms(L_TIMER),
                             "dist": values[L_DIST] / 100 if values.get(L_DIST) is not None else None,
                             "avg_hr": values.get(L_AVG_HR), "max_hr": values.get(L_MAX_HR),
                             "intensity": values.get(L_INTENSITY)})
            continue
        if gnum != RECORD:
            continue
        ts = values.get(F_TIMESTAMP, compressed_ts)
        if ts is None:
            continue
        alt = values.get(F_ENH_ALT)
        if alt is None:
            alt = values.get(F_ALT)
        rows.append((
            ts + FIT_EPOCH,
            values[F_DIST] / 100 if values.get(F_DIST) is not None else None,
            values.get(F_HR),
            alt / 5 - 500 if alt is not None else None,
            values.get(F_LAT),
            values.get(F_LONG),
        ))
    return rows, sets, laps, session
