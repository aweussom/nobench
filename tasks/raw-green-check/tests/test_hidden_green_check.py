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


FAKE_ENGINE = """#!{python}
import os, subprocess, sys
command, model, *rest = sys.argv[1:]
out = rest[-2]
subprocess.run([sys.executable, "-B", "-X", "utf8", os.environ["REAL_PROTO"], os.environ["REAL_ROOT"], os.environ["STYLE"], *rest], check=True)
mode = os.environ["MODE"]
if mode == "different":
    data = bytearray(open(out, "rb").read())
    at = next(i for i in range(22, len(data)) if data[i] & 0xF0 == 0x90 and data[i + 1] == 60)
    data[at + 1] = 61
    open(out, "wb").write(data)
if mode == "missing":
    os.remove(out)
sys.exit(3 if mode == "engine fails" else 0)
"""
FAKE_PROTO = """import os, subprocess, sys
subprocess.run([sys.executable, "-B", "-X", "utf8", os.environ["REAL_PROTO"], *sys.argv[1:]], check=True)
sys.exit(3)
"""


class TestParityExitCode(unittest.TestCase):
    """The script runs in a copy of the repository with a stand-in for the C++ engine."""

    def code(self, mode):
        with tempfile.TemporaryDirectory() as folder:
            root, corpus = Path(folder) / "repo", Path(folder) / "corpus"
            corpus.mkdir()
            for name in ("tools", "_bench"):
                shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
            (corpus / "t.sty").write_bytes(main_a([rule(12)], [12]))
            exe = root / "engine" / "build" / "StyleEngine_artefacts" / "Release" / "StyleEngine.exe"
            exe.parent.mkdir(parents=True)
            exe.write_text(FAKE_ENGINE.format(python=sys.executable), encoding="utf-8")
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
            (root / "_bench" / "example-song.txt").write_text("Main A: C | F\n", encoding="utf-8")
            if mode == "prototype fails":
                (root / "_bench" / "engine_proto.py").write_text(FAKE_PROTO, encoding="utf-8")
            env = dict(os.environ, MODE=mode, STYLE=str(corpus / "t.sty"), REAL_ROOT=str(ROOT),
                       REAL_PROTO=str(ROOT / "_bench" / "engine_proto.py"))
            done = subprocess.run([sys.executable, "-B", "-X", "utf8", str(root / "_bench" / "engine_parity.py"), str(root),
                                   str(corpus), str(Path(folder) / "work")], env=env,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            return done.returncode, done.stdout + done.stderr

    def test_equal_output_is_success(self):
        code, text = self.code("same")
        self.assertEqual(code, 0, text)

    def test_failures(self):
        for mode in ("different", "missing", "engine fails", "prototype fails"):
            with self.subTest(mode=mode):
                code, text = self.code(mode)
                self.assertNotEqual(code, 0, text)


if __name__ == "__main__":
    unittest.main()
