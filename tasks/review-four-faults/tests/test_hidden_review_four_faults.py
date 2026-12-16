"""Hidden test. Self-contained: it builds its own style bytes and runs the tools as a user would."""
import json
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


class TestSharps(unittest.TestCase):
    """A song file must play what the same chords play as a plain chart."""
    STYLE = main_a([rule(11), rule(12)], [11, 12])

    def same(self, song, chart):
        self.assertEqual(play(self.STYLE, song), play(self.STYLE, "Main A", chart))

    def test_root(self):
        self.same("Main A: F#m7 | B7 | E\n", "F#m7 B7 E")

    def test_extension(self):
        self.same("Main A: G7#11 | C\n", "G7#11 C")

    def test_slash_bass(self):
        self.same("Main A: C | D/F# | G\n", "C D/F# G")

    def test_comments_still_work(self):
        self.same("# whole line, F#\nMain A: C | F#m # trailing, F#\n\n   # indented\nMain A: C#\t# after a tab\n", "C F#m C#")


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


class TestBreak(unittest.TestCase):
    def setUp(self):
        events = [(0, marker("Ending A")), (0, on(10)), (BAR, marker("Break AA")), (BAR, on(10)),
                  (2 * BAR, marker("Main B")), (2 * BAR, on(10)), (3 * BAR, on(10, 61))]
        self.data = style_bytes(events, [(n, [rule(10)]) for n in ("Ending A", "Break AA", "Main B")])

    def test_report(self):
        from tools.style_reader import read_style
        from tools.section_report import build_report
        spans = {s.name: (s.start, s.end) for s in build_report(read_style(self.data)).sections}
        self.assertEqual(spans.get("Ending A"), (0, BAR))
        self.assertEqual(spans.get("Break AA"), (BAR, 2 * BAR))
        self.assertIn("Main B", spans)

    def test_exported_model(self):
        from tools.export_style_model import export
        bars = [(s["name"], s["bars"]) for s in export(self.data, "t.sty")["sections"]]
        self.assertEqual(bars, [("Ending A", 1.0), ("Break AA", 1.0), ("Main B", 1.0)])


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


BUGS = {"TestSharps": "sharps", "TestMutedChord": "muted", "TestBreak": "break", "TestParityExitCode": "parity"}
# These pass on the code before the fix, so passing them earns nothing and failing them means something broke.
ALREADY_RIGHT = {"test_allowed_chord_still_moves_the_note", "test_no_chord_still_stops_the_note", "test_equal_output_is_success"}


class Parts(unittest.TextTestResult):
    """Keeps the outcome of every check, with each subtest as a check of its own.

    Why: pass or fail gives 0 to an attempt that fixed three bugs of four, and to one that fixed none.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.checks = {}

    def note(self, test, name, passed):
        """Record one check. In: the test case, the check's name, whether it passed. Out: nothing."""
        self.checks.setdefault(type(test).__name__, {})[name] = passed

    def addSuccess(self, test):
        super().addSuccess(test)
        if not any(name.startswith(test._testMethodName + " ") for name in self.checks.get(type(test).__name__, {})):
            self.note(test, test._testMethodName, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.note(test, test._testMethodName, False)

    def addError(self, test, err):
        super().addError(test, err)
        self.note(test, test._testMethodName, False)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        self.note(test, f"{test._testMethodName} {dict(subtest.params)}", err is None)

    def summary(self):
        """Say how far each bug got.

        Why: the runners copy this into the result row. Out: dict with "fixed" (bugs where every check passes), "of",
        one word per bug (fixed, partly = at least one check that failed before the fix now passes, no), and "broke"
        (checks that passed before the fix and fail now).
        """
        out, broke = {}, []
        for case, bug in BUGS.items():
            checks = self.checks.get(case, {})
            gained = [ok for name, ok in checks.items() if name not in ALREADY_RIGHT]
            broke += [name for name, ok in checks.items() if name in ALREADY_RIGHT and not ok]
            out[bug] = "fixed" if checks and all(checks.values()) else "partly" if any(gained) else "no"
        return {"fixed": list(out.values()).count("fixed"), "of": len(BUGS), **out, "broke": broke}


if __name__ == "__main__":
    result = unittest.main(testRunner=unittest.TextTestRunner(resultclass=Parts), exit=False).result
    print("PARTS " + json.dumps(result.summary()))
    sys.exit(not result.wasSuccessful())
