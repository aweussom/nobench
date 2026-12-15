from struct import pack
import unittest

from tools.style_reader import read_style
from tools.section_report import build_report

PPQN = 480
BAR = PPQN * 4
MAJOR_FAMILY = 0x03FFF800FF  # all chord types except k 8-18
MINOR_FAMILY = 0x000007FF00  # k 8-18: min ... dim7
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
    """events: (tick, bytes) in order; returns MTrk body ending with End of Track."""
    body, now = b"", 0
    for tick, data in events:
        body += vlq(tick - now) + data
        now = tick
    return body + vlq(0) + b"\xff\x2f\x00"


def marker(name):
    return b"\xff\x06" + bytes([len(name)]) + name.encode()


def note(channel, key=60):
    return bytes([0x90 | channel - 1, key, 100])


def rule(source, destination, chords=ALL_CHORDS, roots=0x0FFF, chord_type=2, ntr=1):
    raw = bytearray(27)
    raw[0], raw[9] = source - 1, destination - 1
    raw[1:9] = b"Test    "
    raw[11:13] = roots.to_bytes(2, "big")
    raw[13:18] = chords.to_bytes(5, "big")
    raw[19] = chord_type
    raw[20:26] = bytes([ntr, 2, 6, 0, 127, 1])
    return chunk(b"Ctab", bytes(raw))


def style(events, groups):
    casm = b"".join(chunk(b"CSEG", chunk(b"Sdec", names.encode()) + b"".join(rules))
                    for names, rules in groups)
    header = b"MThd" + pack(">IHHH", 6, 0, 1, PPQN)
    return read_style(header + chunk(b"MTrk", track(events)) + chunk(b"CASM", casm))


def section(report, name):
    return next(s for s in report.sections if s.name == name)


class TestSectionReport(unittest.TestCase):
    def test_setup_patch_replaced_on_boundary_tick_before_first_note(self):
        events = [
            (0, marker("SInt")),
            (0, b"\xb8\x00\x7e"), (0, b"\xb8\x20\x08"), (0, b"\xc8\x2d"),  # ch 9: 126/8/45
            (BAR, marker("Main A")),
            (BAR, b"\xb8\x20\x00"), (BAR, b"\xc8\x2b"),  # ch 9: 126/0/43 on the boundary
            (BAR, note(9)), (BAR + 10, b"\x80\x3c\x00"),
        ]
        report = build_report(style(events, [("Main A", [rule(9, 9)])]))
        main = section(report, "Main A")
        self.assertEqual([s.name for s in report.sections], ["Main A"])
        self.assertEqual(main.channels[0].patches, [(126, 0, 43)])
        self.assertEqual((main.start, main.bars), (BAR, 0.0 + 10 / BAR))

    def test_each_section_starts_from_setup_not_previous_section(self):
        events = [
            (0, marker("SInt")), (0, b"\xca\x21"),
            (BAR, marker("Main A")), (BAR, b"\xca\x22"), (BAR, note(11)),
            (2 * BAR, marker("Main B")), (2 * BAR, note(11)),
            (3 * BAR, b"\x8a\x3c\x00"),
        ]
        report = build_report(style(events, [("Main A,Main B", [rule(11, 11)])]))
        self.assertEqual(section(report, "Main A").channels[0].patches, [(None, None, 34)])
        self.assertEqual(section(report, "Main B").channels[0].patches, [(None, None, 33)])

    def test_routing_swaps_bass_and_percussion_for_target(self):
        events = [(0, marker("Main A")), (0, note(1)), (0, note(3))]
        report = build_report(style(events, [("Main A", [rule(1, 9), rule(3, 11)])]))
        channels = section(report, "Main A").channels
        self.assertEqual([(c.source, c.destination, c.target_track, c.target_channel) for c in channels],
                         [(1, 9, "Percussion", 11), (3, 11, "Bass", 9)])

    def test_complementary_chord_masks_become_two_cells(self):
        events = [(0, marker("Fill In AA")), (0, note(13)), (0, note(14))]
        rules = [rule(13, 11, MAJOR_FAMILY, chord_type=0), rule(14, 11, MINOR_FAMILY, chord_type=8)]
        fill = section(build_report(style(events, [("Fill In AA", rules)])), "Fill In AA")
        self.assertEqual(len(fill.cells), 2)
        self.assertEqual(fill.cells[1][:2], ["min", "min6"])
        self.assertEqual([c.source_chord for c in fill.channels], ["C Maj", "C min"])
        self.assertTrue(fill.fits)
        self.assertEqual(fill.issues, [])

    def test_silent_rules_do_not_create_cells(self):
        events = [(0, marker("Intro A")), (0, note(10))]
        rules = [rule(10, 10), rule(13, 11, MAJOR_FAMILY), rule(14, 11, MINOR_FAMILY)]
        intro = section(build_report(style(events, [("Intro A", rules)])), "Intro A")
        self.assertEqual(len(intro.cells), 1)

    def test_reports_overflow_overlap_roots_guitar_and_unrouted_notes(self):
        dominant = 0x003FF80000
        events = [(0, marker("Ending A")), *((0, note(ch)) for ch in (1, 2, 3, 5, 6, 7))]
        rules = [
            rule(1, 12, MAJOR_FAMILY & ~dominant), rule(2, 12, MINOR_FAMILY), rule(3, 12, dominant),
            rule(5, 13, roots=0x0FFE), rule(6, 13, ntr=2),
        ]
        ending = section(build_report(style(events, [("Ending A", rules)])), "Ending A")
        self.assertFalse(ending.fits)
        self.assertIn("3 chord cells for 2 target CV slots", ending.issues)
        self.assertIn("source channel 5 mutes roots C", ending.issues)
        self.assertIn("source channel 6 uses Guitar NTR", ending.issues)
        self.assertIn("source channel 7 has notes but no CASM rule", ending.issues)
        self.assertIn("2 sources share Yamaha channel 13 on Maj", ending.issues)

    def test_unmapped_extra_section(self):
        events = [(0, marker("Intro D")), (0, note(10))]
        intro = section(build_report(style(events, [("Intro D", [rule(10, 10)])])), "Intro D")
        self.assertIsNone(intro.target_marker)
        self.assertIn("no target element for this Yamaha section", intro.issues)


if __name__ == "__main__":
    unittest.main()
