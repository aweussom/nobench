import json
import unittest

from tests.test_section_report import BAR, chunk, marker, note, rule, track
from tools.export_style_model import SCHEMA, export
from struct import pack

PPQN = 480


def ctb2(source, destination, chords, bass_on=False):
    raw = bytearray(47)
    raw[0], raw[9] = source - 1, destination - 1
    raw[1:9] = b"Guitar  "
    raw[11:13] = (0x0FFF).to_bytes(2, "big")
    raw[13:18] = chords.to_bytes(5, "big")
    raw[18], raw[19] = 0, 2
    raw[20:22] = bytes([52, 127])
    raw[22:28] = bytes([0, 0x81 if bass_on else 0x01, 3, 40, 51, 2])
    raw[28:34] = bytes([2, 1, 3, 52, 127, 1])
    raw[34:40] = bytes([1, 2, 7, 0, 127, 1])
    return chunk(b"Ctb2", bytes(raw))


def style_bytes(events, groups):
    casm = b"".join(chunk(b"CSEG", chunk(b"Sdec", names.encode()) + b"".join(rules))
                    for names, rules in groups)
    header = b"MThd" + pack(">IHHH", 6, 0, 1, PPQN)
    return header + chunk(b"MTrk", track(events)) + chunk(b"CASM", casm)


class TestExportStyleModel(unittest.TestCase):
    def setUp(self):
        events = [
            (0, b"\xff\x51\x03\x07\xa1\x20"),               # 120 bpm
            (0, b"\xff\x03\x0aTest\0\0\0\0\0\0"),          # track name padded with NULs
            (0, marker("SInt")),
            (0, b"\xb0\x00\x08"), (0, b"\xb0\x20\x01"), (0, b"\xc0\x12"),
            (BAR, marker("Main A")),
            (BAR, b"\xb0\x0b\x64"),
            (BAR, note(11, 36)), (BAR + 240, bytes([0x80 | 10, 36, 0])),
            (BAR + 480, note(13, 60)), (BAR + 600, bytes([0x90 | 12, 60, 0])),   # note-on with velocity 0 ends it
            (BAR + 960, note(13, 64)),                                         # never ended: closed at the section end
            (2 * BAR, marker("Main B")),
            (2 * BAR, note(11, 38)), (2 * BAR + 100, bytes([0x80 | 10, 38, 0])),
        ]
        cntt = chunk(b"Cntt", bytes([12, 0x42]))
        groups = [("Main A", [rule(11, 11), ctb2(13, 13, 0x07FFFFFFFF, bass_on=True), cntt]),
                  ("Main B", [rule(11, 11, ntr=0)])]
        self.model = export(style_bytes(events, groups), "test.sty")

    def test_header_setup_and_sections(self):
        model = self.model
        self.assertEqual(model["schema"], SCHEMA)
        self.assertEqual(model["name"], "Test")
        self.assertEqual((model["ppqn"], model["tempo"], model["timeSignature"]), (480, 120.0, [4, 4]))
        self.assertEqual(model["setup"], [[0, 0xB0, 0, 8], [0, 0xB0, 32, 1], [0, 0xC0, 0x12]])
        self.assertEqual([s["name"] for s in model["sections"]], ["Main A", "Main B"])
        self.assertEqual(model["sections"][0]["bars"], 1.0)
        json.dumps(model)                                   # serializable as is

    def test_notes_are_paired_relative_and_closed_at_section_end(self):
        main_a = self.model["sections"][0]
        self.assertEqual(main_a["notes"], [[0, 10, 36, 100, 240], [480, 12, 60, 100, 120], [960, 12, 64, 100, 960]])
        self.assertEqual(main_a["events"], [[0, 0xB0, 11, 100]])
        self.assertEqual(self.model["sections"][1]["notes"], [[0, 10, 38, 100, 100]])

    def test_rules_keep_named_fields_and_raw_bytes(self):
        rules = self.model["sections"][0]["rules"]
        self.assertEqual([(r["table"], r["source"], r["destination"]) for r in rules], [("Ctab", 10, 10), ("Ctb2", 12, 12)])
        guitar = rules[1]
        self.assertEqual((guitar["sourceRoot"], guitar["sourceType"], guitar["roots"]), (0, 2, 0x0FFF))
        self.assertEqual(guitar["chords"], (1 << 34) - 1)
        self.assertTrue(guitar["autostart"])
        self.assertEqual(guitar["middleRange"], [52, 127])
        self.assertEqual(guitar["registers"][0], {"ntr": 0, "ntt": 1, "bassOn": True, "highKey": 3,
                                                  "low": 40, "high": 51, "rtr": 2, "raw": "008103283302"})
        self.assertEqual(guitar["registers"][1]["ntr"], 2)
        self.assertEqual(len(bytes.fromhex(guitar["raw"])), 47)
        self.assertEqual(self.model["sections"][0]["nttOverrides"], [{"source": 12, "value": 0x42}])
        self.assertIsNone(rules[0]["middleRange"])
        self.assertEqual(self.model["sections"][1]["rules"][0]["registers"][0]["ntr"], 0)


if __name__ == "__main__":
    unittest.main()
