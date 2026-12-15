"""Every channel event of a MIDI file, in file order, for comparing two engines' output.

Usage:
    python -B -X utf8 _bench/midi_events.py <a.mid> <b.mid>

Why: compare_midi.py compares notes only. Since the engine also carries controllers, programs
and bends (2026-12-13), C++ and the prototype must agree on those too, and on their order at one
tick (a program before the note it is for). Prints whether the two event lists are equal and,
if not, the first difference.
"""
import sys
from pathlib import Path


def read_events(path):
    """[(tick, status, data bytes)] for channel events of every track, in file order (running
    status resolved; meta and SysEx skipped)."""
    data = Path(path).read_bytes()
    pos, out = 14, []
    while pos < len(data):
        size = int.from_bytes(data[pos + 4:pos + 8], "big")
        if data[pos:pos + 4] == b"MTrk":
            i, end, tick, status = pos + 8, pos + 8 + size, 0, 0
            while i < end:
                delta = 0
                while True:
                    byte = data[i]; i += 1
                    delta = (delta << 7) | (byte & 0x7F)
                    if byte < 0x80:
                        break
                tick += delta
                if data[i] >= 0x80:
                    status = data[i]; i += 1
                if status == 0xFF:
                    i += 1
                    length = 0
                    while True:
                        byte = data[i]; i += 1
                        length = (length << 7) | (byte & 0x7F)
                        if byte < 0x80:
                            break
                    i += length
                    continue
                if status in (0xF0, 0xF7):
                    length = 0
                    while True:
                        byte = data[i]; i += 1
                        length = (length << 7) | (byte & 0x7F)
                        if byte < 0x80:
                            break
                    i += length
                    continue
                count = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
                payload = bytes(data[i:i + count]); i += count
                if status & 0xF0 == 0x90 and payload[1] == 0:          # note-on velocity 0 is a note-off
                    out.append((tick, 0x80 | (status & 0x0F), bytes([payload[0], 0])))
                else:
                    out.append((tick, status, payload))
        pos += 8 + size
    return out


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    a, b = (read_events(p) for p in sys.argv[1:3])
    norm = lambda evs: [(t, s, d if s & 0xF0 != 0x80 else d[:1]) for t, s, d in evs]   # note-off velocity may differ
    a, b = norm(a), norm(b)
    if a == b:
        print(f"identical: {len(a)} events")
        return
    for k, (x, y) in enumerate(zip(a, b)):
        if x != y:
            print(f"first difference at event {k}: {x} vs {y}")
            print("  a:", a[max(0, k - 3):k + 4])
            print("  b:", b[max(0, k - 3):k + 4])
            break
    else:
        print(f"one is a prefix of the other: {len(a)} vs {len(b)} events")
    sys.exit(1)


if __name__ == "__main__":
    main()
