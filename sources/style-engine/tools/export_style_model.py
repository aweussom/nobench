"""Export a Yamaha style to the style model (JSON) that the C++ engine reads.

Usage:
    python -B -X utf8 tools/export_style_model.py <style file> [-o model.json]

Why: the C++ engine never parses SFF itself. Python reads each style once with
read_style() and writes this model, so the parser contract lives in one place.


The model holds what the style says, not what the engine decides: notes and other channel
events per section, the SInt setup, and each section's CASM rules with their fields named and
their raw bytes kept. Channels are 0-15 and ticks are relative to the section start.

Schema "style-model/1":
    schema, source {file, sha256, bytes}, name, ppqn, tempo (bpm), timeSignature [num, den],
    warnings [text],
    setup [[tick, byte, byte, ...]]         SInt channel and SysEx events, in file order
    sections [{
        name, length (ticks), bars,
        notes  [[tick, channel, note, velocity, duration]]   sorted by tick, then channel, note
        events [[tick, byte, byte, ...]]     other channel and SysEx events, in file order
        rules  [{table "Ctab"|"Ctb2", source, destination, sourceRoot, sourceType,
                 roots (12-bit mask, bit n = pitch class n plays), chords (34-bit mask, bit k
                 = chord type k plays), autostart, middleRange [low, high] (Ctb2) or null,
                 registers [{ntr, ntt, bassOn, highKey, low, high, rtr, raw}], raw}]
        nttOverrides [{source, value}]        Cntt records, kept but not applied
    }]
A note still sounding at the section end is closed there. SInt is not a section here.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.style_reader import read_style  # noqa: E402
from tools.section_report import SETUP, events_between, section_intervals, time_signature  # noqa: E402

SCHEMA = "style-model/1"


def event_bytes(event):
    return [event.status, *event.data]


def register(raw):
    """One 6-byte register: NTR, NTT (bit 7 = bass on), high key, low and high note limit, RTR."""
    return {"ntr": raw[0], "ntt": raw[1] & 0x7F, "bassOn": bool(raw[1] & 0x80), "highKey": raw[2],
            "low": raw[3], "high": raw[4], "rtr": raw[5], "raw": raw.hex()}


def rule_model(rule):
    chords = int.from_bytes(rule.chord_filter, "big")
    return {"table": rule.tag.decode("ascii"), "source": rule.source, "destination": rule.destination,
            "sourceRoot": rule.source_chord[0], "sourceType": rule.source_chord[1],
            "roots": int.from_bytes(rule.note_filter, "big") & 0x0FFF,
            "chords": chords & ((1 << 34) - 1), "autostart": bool(chords >> 34 & 1),
            "middleRange": list(rule.middle_range) if rule.middle_range else None,
            "registers": [register(r) for r in rule.registers], "raw": rule.raw.hex()}


def channel_events(events):
    return [e for e in events if e.meta_type is None]


def section_model(style, name, start, end):
    notes, others, sounding = [], [], {}
    for e in channel_events(events_between(style, start, end)):
        kind, channel = e.status & 0xF0, e.status & 0x0F
        tick = e.tick - start
        if e.status < 0xF0 and kind in (0x80, 0x90) and len(e.data) == 2:
            key = (channel, e.data[0])
            if kind == 0x90 and e.data[1] > 0:
                sounding.setdefault(key, []).append((tick, e.data[1]))
            elif sounding.get(key):
                on, velocity = sounding[key].pop(0)
                notes.append([on, channel, e.data[0], velocity, tick - on])
            continue
        others.append([tick, *event_bytes(e)])
    for (channel, note), started in sounding.items():
        notes += [[on, channel, note, velocity, end - start - on] for on, velocity in started]
    notes.sort()
    rules, overrides = [], []
    for names, group in style.groups:
        if name in names:
            for rule in group:
                if rule.destination is None:
                    overrides.append({"source": rule.source, "value": rule.ntt_override})
                else:
                    rules.append(rule_model(rule))
            break
    return {"name": name, "length": end - start, "notes": notes, "events": others,
            "rules": rules, "nttOverrides": overrides}


def export(data, file_name=""):
    """The style model as a dict, from a style file's bytes."""
    style = read_style(data)
    numerator, denominator = time_signature(style)
    bar = style.ppqn * 4 * numerator // denominator
    tempo = next((60_000_000 / int.from_bytes(e.data[:3], "big") for e in style.events
                  if e.meta_type == 0x51 and len(e.data) >= 3), 120.0)
    # Track names are often padded with NULs, which end a string in C++ JSON readers.
    title = next((e.data.decode("latin1").split("\0")[0].strip() for e in style.events if e.meta_type == 0x03), "")
    setup, sections = [], []
    for name, start, end in section_intervals(style):
        if name == SETUP:
            setup = [[e.tick - start, *event_bytes(e)] for e in channel_events(events_between(style, start, end))]
            continue
        section = section_model(style, name, start, end)
        section["bars"] = round(section["length"] / bar, 3)
        sections.append(section)
    return {"schema": SCHEMA,
            "source": {"file": file_name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)},
            "name": title, "ppqn": style.ppqn, "tempo": round(tempo, 3), "timeSignature": [numerator, denominator],
            "warnings": sorted(style.warnings), "setup": setup, "sections": sections}


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("style")
    parser.add_argument("-o", "--output")
    args = parser.parse_args()
    path = Path(args.style)
    model = export(path.read_bytes(), path.name)
    text = json.dumps(model, ensure_ascii=False, separators=(",", ":"))
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        notes = sum(len(s["notes"]) for s in model["sections"])
        print(f"{path.name}: {len(model['sections'])} sections, {notes} notes; wrote {args.output}")
    else:
        print(text)


if __name__ == "__main__":
    main()
