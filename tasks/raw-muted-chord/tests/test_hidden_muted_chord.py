"""Hidden test. Self-contained: it builds its own style bytes and runs the tools as a user would."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from struct import pack

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PPQN, BAR = 480, 1920
ALL_CHORDS = 0x03FFFFFFFF


def chunk(tag, body):
    return tag + pack(">I", len(body)) + body


def vlq(value):
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append(0x80 | value & 0x7F)
        value >>= 7
    return bytes(reversed(out))


def track(events):
    body, now = b"", 0
    for tick, data in events:
        body += vlq(tick - now) + data
        now = tick
    return body + vlq(0) + b"\xff\x2f\x00"


def marker(name):
    return b"\xff\x06" + bytes([len(name)]) + name.encode()


def on(channel, key=60):
    return bytes([0x90 | channel - 1, key, 100])


def off(channel, key=60):
    return bytes([0x80 | channel - 1, key, 0])


def rule(channel, chords=ALL_CHORDS, roots=0x0FFF, rtr=1):
    raw = bytearray(27)
    raw[0], raw[9] = channel - 1, channel - 1
    raw[1:9] = b"Test    "
    raw[11:13] = roots.to_bytes(2, "big")
    raw[13:18] = chords.to_bytes(5, "big")
    raw[19] = 2
    raw[20:26] = bytes([1, 2, 6, 0, 127, rtr])
    return chunk(b"Ctab", bytes(raw))


def style_bytes(events, groups):
    casm = b"".join(chunk(b"CSEG", chunk(b"Sdec", names.encode()) + b"".join(rules)) for names, rules in groups)
    return b"MThd" + pack(">IHHH", 6, 0, 1, PPQN) + chunk(b"MTrk", track(events)) + chunk(b"CASM", casm)


def main_a(rules, channels):
    """One bar of Main A with a C4 held through it on every channel given."""
    events = [(0, b"\xff\x51\x03\x07\xa1\x20"), (0, marker("SInt")), (0, marker("Main A"))]
    events += [(0, on(c)) for c in channels] + [(BAR - 1, off(c)) for c in channels] + [(BAR, b"\xff\x01\x00")]
    return style_bytes(events, [("Main A", rules)])


def notes_of(path):
    """[(tick, 'on'|'off', channel, key)] of a MIDI file, read here and not with the repository's reader."""
    data, pos, out = Path(path).read_bytes(), 14, []

    def number(i):
        value = 0
        while True:
            value = value << 7 | data[i] & 0x7F
            i += 1
            if data[i - 1] < 0x80:
                return value, i
    while pos < len(data):
        size = int.from_bytes(data[pos + 4:pos + 8], "big")
        i, end, tick, status = pos + 8, pos + 8 + size, 0, 0
        while i < end:
            delta, i = number(i)
            tick += delta
            if data[i] >= 0x80:
                status = data[i]
                i += 1
            if status == 0xFF:
                length, i = number(i + 1)
                i += length
            elif status in (0xF0, 0xF7):
                length, i = number(i)
                i += length
            else:
                count = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
                body = data[i:i + count]
                i += count
                if status & 0xF0 in (0x80, 0x90):
                    kind = "on" if status & 0xF0 == 0x90 and body[1] else "off"
                    out.append((tick, kind, (status & 15) + 1, body[0]))
        pos = end
    return sorted(out)


def play(style, *how):
    """Run the prototype: how = (song text,) or (section, chart). Returns its notes."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "t.sty").write_bytes(style)
        if len(how) == 1:
            (folder / "s.txt").write_text(how[0], encoding="utf-8")
            how = (str(folder / "s.txt"),)
        done = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "_bench" / "engine_proto.py"), str(ROOT),
                               str(folder / "t.sty"), *how, "120", str(folder / "o.mid")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise AssertionError(done.stderr)
        return notes_of(folder / "o.mid")


class TestMutedChord(unittest.TestCase):
    """One bar of two chords over a note held through the bar."""

    def sounding(self, song, **masks):
        return [n for n in play(main_a([rule(12, **masks)], [12]), song) if n[2] == 12]

    def test_muted_root_stops_the_note(self):
        for rtr in (1, 2, 3, 4):
            with self.subTest(rtr=rtr):
                self.assertEqual(self.sounding("Main A: C F\n", roots=0x0001, rtr=rtr),
                                 [(0, "on", 12, 60), (BAR // 2, "off", 12, 60)])

    def test_muted_type_stops_the_note(self):
        # bits 8-18 are the minor family
        self.assertEqual(self.sounding("Main A: C Cm\n", chords=0x03FFF800FF),
                         [(0, "on", 12, 60), (BAR // 2, "off", 12, 60)])

    def test_allowed_chord_still_moves_the_note(self):
        started = [n for n in self.sounding("Main A: C F\n") if n[1] == "on"]
        self.assertEqual(started, [(0, "on", 12, 60), (BAR // 2, "on", 12, 65)])

    def test_no_chord_still_stops_the_note(self):
        self.assertEqual(self.sounding("Main A: C N.C.\n"), [(0, "on", 12, 60), (BAR // 2, "off", 12, 60)])


if __name__ == "__main__":
    unittest.main()
