from struct import pack
import unittest

from tools.style_reader import INVALID_MIDI_DATA, StyleError, read_style


HEADER = b"MThd" + pack(">IHHH", 6, 0, 1, 480)
END_OF_TRACK = b"\x00\xff\x2f\x00"
TRACK = b"\x00\xff\x06\x04CASM\x00\x99\x24\x60\x83\x60\x24\x00" + END_OF_TRACK


def chunk(tag, body, declared_length=None):
    length = len(body) if declared_length is None else declared_length
    return tag + pack(">I", length) + body


def casm(table=b"Ctab", size=27, declared_length=None, sections=b"Main A,Main B", settings=None):
    rule = bytearray(size)
    rule[0], rule[9], rule[19] = 2, 8, 8
    if settings:
        rule[20:20 + len(settings)] = settings
    records = chunk(b"Sdec", sections) + chunk(table, rule)
    records += chunk(b"Cntt", b"\x02\x81")
    return chunk(b"CASM", chunk(b"CSEG", records), declared_length)


class TestStyleAudit(unittest.TestCase):
    def test_event_boundaries_override_both_length_errors(self):
        for adjustment in (-1, 67):
            with self.subTest(adjustment=adjustment):
                style = read_style(HEADER + chunk(b"MTrk", TRACK, len(TRACK) + adjustment) + casm())
                self.assertEqual(style.smf(), HEADER + chunk(b"MTrk", TRACK))
                self.assertEqual(style.markers, [(0, "CASM")])
                self.assertEqual(style.events[-2].tick, 480)
                self.assertEqual(style.events[-2].status, 0x99)
                self.assertIn("MTrk length differs from End of Track", style.warnings)

    def test_keeps_casm_variants_and_override(self):
        for variant, length in ((b"Ctab", 31), (b"Ctb2", 57)):
            with self.subTest(variant=variant):
                style = read_style(HEADER + chunk(b"MTrk", TRACK) + casm(variant, length))
                sections, (rule, override) = style.groups[0]
                self.assertEqual(sections, ("Main A", "Main B"))
                self.assertEqual((rule.source, rule.destination, rule.source_chord), (2, 8, (0, 8)))
                self.assertEqual(len(rule.raw), length)
                self.assertEqual(override.ntt_override, 0x81)

    def test_zero_length_casm_and_mixed_ots_track_lengths(self):
        tail = chunk(b"MTrk", END_OF_TRACK, 0) + chunk(b"MTrk", END_OF_TRACK)
        source = HEADER + chunk(b"MTrk", TRACK) + casm(declared_length=0) + chunk(b"OTSc", tail, 0)
        style = read_style(source)
        self.assertEqual([c.tag for c in style.chunks], [b"CASM", b"OTSc"])
        self.assertEqual(style.chunks[-1].end, len(source))
        self.assertIn("CASM length differs from structured data", style.warnings)
        self.assertIn("OTSc and nested MTrk use zero lengths", style.warnings)

    def test_duplicate_casm_bytes_are_retained_and_reported(self):
        block = casm()
        duplicate = block[-9:]
        style = read_style(HEADER + chunk(b"MTrk", TRACK) + block + duplicate)
        self.assertEqual(style.trailing_bytes, duplicate)
        self.assertIn("duplicate CASM suffix after container", style.warnings)

    def test_reports_extended_sections_from_markers_and_casm(self):
        track = b"\x00\xff\x06\x07Intro D" + END_OF_TRACK
        source = HEADER + chunk(b"MTrk", track) + casm(sections=b"Ending D")
        style = read_style(source)
        self.assertEqual(style.markers, [(0, "Intro D")])
        self.assertEqual(style.warnings, {"extra Yamaha section: Intro D", "extra Yamaha section: Ending D"})

    def test_guitar_ntr_requires_an_active_register(self):
        settings = bytes([0, 86, 2, 0, 0, 0, 127, 0, 1, 0, 0, 0, 127, 0, 2, 2, 0, 0, 127, 0])
        source = HEADER + chunk(b"MTrk", TRACK) + casm(b"Ctb2", 47, settings=settings)
        style = read_style(source)
        self.assertEqual(style.guitar_routes, [(('Main A', 'Main B'), 3, 9, ('high',))])

    def test_invalid_data_remains_available_at_original_offset(self):
        raw = b"\x00\xb9\x0b\xe5" + END_OF_TRACK
        style = read_style(HEADER + chunk(b"MTrk", raw) + casm())
        self.assertIn(INVALID_MIDI_DATA, style.warnings)
        self.assertEqual(style.events[0].offset, 22)
        self.assertEqual(style.events[0].data, b"\x0b\xe5")
        self.assertEqual(style.smf(), HEADER + chunk(b"MTrk", raw))

    def test_rejects_unstructured_casm(self):
        with self.assertRaisesRegex(StyleError, "no CSEG records"):
            read_style(HEADER + chunk(b"MTrk", TRACK) + chunk(b"CASM", b"unstructured"))


if __name__ == "__main__":
    unittest.main()
