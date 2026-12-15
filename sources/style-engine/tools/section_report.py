"""Report Yamaha style sections, routing, patches and chord cells against target targets.

The report interprets the source only. It writes no target data and decides no merges.
"""

import argparse
from collections import Counter
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.style_reader import STYLE_SUFFIXES, StyleError, read_style  # noqa: E402


# Yamaha chord type k is bit k of the 5-byte Ctab/Ctb2 chord mask, LSB first; a set bit
# means the channel plays and bit 34 is autostart. The source chord type uses the same k.
# Source: JJazzLab CtabChannelSettings.setMutedChords and YamChord.ALL_CHORDS, rev. cd1944afd.
CHORD_TYPES = (
    "Maj", "Maj6", "Maj7", "Maj7#11", "Maj(9)", "Maj7(9)", "Maj6(9)", "aug",
    "min", "min6", "min7", "m7b5", "min(9)", "min7(9)", "min7(11)", "minMaj7", "minMaj7(9)",
    "dim", "dim7", "7th", "7sus4", "7b5", "7(9)", "7#11", "7(13)", "7(b9)", "7(b13)", "7(#9)",
    "Maj7aug", "7aug", "1+8", "1+5", "sus4", "1+2+5",
)
PITCH_CLASSES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
ALL_ROOTS = 0x0FFF

# Yamaha destination channel (1-16) -> Yamaha role, target track and target MIDI channel.
# The target is another arranger keyboard.
ROUTES = {
    9: ("Rhythm 1", "Percussion", 11),
    10: ("Rhythm 2", "Drum", 10),
    11: ("Bass", "Bass", 9),
    12: ("Chord 1", "Acc 1", 12),
    13: ("Chord 2", "Acc 2", 13),
    14: ("Pad", "Acc 3", 14),
    15: ("Phrase 1", "Acc 4", 15),
    16: ("Phrase 2", "Acc 5", 16),
}

# Yamaha section -> (target marker prefix, CV slots).
# The Break slot count and marker name are unconfirmed until a target export exists.
ELEMENTS = {
    **{f"Main {x}": (f"v{i}", 6) for i, x in enumerate("ABCD", 1)},
    **{f"Fill In {x}{x}": (f"f{i}", 2) for i, x in enumerate("ABCD", 1)},
    "Fill In BA": ("br", 2),
    **{f"Intro {x}": (f"i{i}", 2) for i, x in enumerate("ABC", 1)},
    **{f"Ending {x}": (f"e{i}", 2) for i, x in enumerate("ABC", 1)},
}
SECTION_NAMES = set(ELEMENTS) | {"Intro D", "Ending D"}
SETUP = "SInt"


@dataclass
class Channel:
    source: int
    notes: int
    patches: list[tuple[int | None, int | None, int | None]]
    destination: int | None = None
    role: str | None = None
    target_track: str | None = None
    target_channel: int | None = None
    source_chord: str | None = None
    plays_on: list[str] = field(default_factory=list)
    muted_roots: list[str] = field(default_factory=list)
    guitar: bool = False


@dataclass
class Section:
    name: str
    start: int
    end: int
    bars: float
    target_marker: str | None
    cv_slots: int | None
    channels: list[Channel]
    cells: list[list[str]]
    issues: list[str]

    @property
    def fits(self):
        return self.cv_slots is not None and len(self.cells) <= self.cv_slots


@dataclass
class Report:
    ppqn: int
    time_signature: tuple[int, int]
    sections: list[Section]
    warnings: list[str]


def chord_bits(rule):
    return int.from_bytes(rule.chord_filter, "big")


def is_guitar(rule):
    if rule.tag == b"Ctb2":
        return bool(rule.guitar_registers)
    return bool(rule.registers) and rule.registers[0][0] == 2


def section_intervals(style):
    end_of_track = style.events[-1].tick
    marks = [(tick, name) for tick, name in style.markers if name in SECTION_NAMES or name == SETUP]
    intervals = []
    for index, (tick, name) in enumerate(marks):
        end = marks[index + 1][0] if index + 1 < len(marks) else end_of_track
        intervals.append((name, tick, end))
    return intervals


def time_signature(style):
    for event in style.events:
        if event.meta_type == 0x58 and len(event.data) >= 2:
            return event.data[0], 2 ** event.data[1]
    return 4, 4


def rules_for(style, section):
    """Return the CASM rules of the first CSEG naming the section."""
    for names, rules in style.groups:
        if section in names:
            return [rule for rule in rules if rule.destination is not None]
    return None


def scan_channels(events, start_patch):
    """Count notes per channel and record the (MSB, LSB, PC) sounding at each note."""
    patch = {channel: list(values) for channel, values in start_patch.items()}
    notes = Counter()
    used = {}
    for event in events:
        if event.meta_type is not None or event.status >= 0xF0:
            continue
        channel = event.status & 0x0F
        kind = event.status >> 4
        state = patch.setdefault(channel, [None, None, None])
        if kind == 0xB and event.data[0] in (0, 32):
            state[0 if event.data[0] == 0 else 1] = event.data[1]
        elif kind == 0xC:
            state[2] = event.data[0]
        elif kind == 0x9 and len(event.data) == 2 and event.data[1]:
            notes[channel] += 1
            used.setdefault(channel, [])
            if tuple(state) not in used[channel]:
                used[channel].append(tuple(state))
    return notes, used, patch


def chord_cells(rules, sounding):
    """Group chord types by the set of sounding source channels that play on them."""
    cells = {}
    for chord in range(len(CHORD_TYPES)):
        playing = frozenset(rule.source for rule in rules
                            if rule.source in sounding and chord_bits(rule) >> chord & 1)
        cells.setdefault(playing, []).append(chord)
    ordered = sorted(cells.items(), key=lambda item: item[1][0])
    return [(playing, chords) for playing, chords in ordered]


def events_between(style, start, end):
    """Events from `start` up to `end`; events on the End of Track tick belong to the last section."""
    last = style.events[-1].tick
    return [e for e in style.events if start <= e.tick < end or e.tick == end == last]


def build_report(style):
    intervals = section_intervals(style)
    setup_patch = {}
    for name, start, end in intervals:
        if name == SETUP:
            _, _, setup_patch = scan_channels(events_between(style, start, end), {})
            break
    numerator, denominator = time_signature(style)
    bar = style.ppqn * 4 * numerator // denominator

    sections = []
    for name, start, end in intervals:
        if name == SETUP:
            continue
        # Events on the end tick belong to the next section; setup events at `start` apply first.
        notes, used, _ = scan_channels(events_between(style, start, end), setup_patch)
        rules = rules_for(style, name)
        marker, slots = ELEMENTS.get(name, (None, None))
        issues = []
        if marker is None:
            issues.append("no target element for this Yamaha section")
        if rules is None:
            issues.append("no CASM group names this section")
            rules = []
        by_source = {}
        for rule in rules:
            by_source.setdefault(rule.source, []).append(rule)

        channels = []
        for source in sorted(notes):
            channel = Channel(source + 1, notes[source], used[source])
            matching = by_source.get(source, [])
            if not matching:
                issues.append(f"source channel {source + 1} has notes but no CASM rule")
            for rule in matching[:1]:
                destination = rule.destination + 1
                role, track, target_channel = ROUTES[destination]
                channel.destination = destination
                channel.role, channel.target_track, channel.target_channel = role, track, target_channel
                root, chord_type = rule.source_chord
                channel.source_chord = f"{PITCH_CLASSES[root % 12]} {CHORD_TYPES[chord_type]}" \
                    if chord_type < len(CHORD_TYPES) else f"{PITCH_CLASSES[root % 12]} type {chord_type}"
                bits = chord_bits(rule)
                channel.plays_on = [c for k, c in enumerate(CHORD_TYPES) if bits >> k & 1]
                roots = int.from_bytes(rule.note_filter, "big") & ALL_ROOTS
                channel.muted_roots = [p for k, p in enumerate(PITCH_CLASSES) if not roots >> k & 1]
                channel.guitar = is_guitar(rule)
            if len(matching) > 1:
                issues.append(f"source channel {source + 1} has {len(matching)} CASM rules")
            if channel.muted_roots:
                issues.append(f"source channel {source + 1} mutes roots {','.join(channel.muted_roots)}")
            if channel.guitar:
                issues.append(f"source channel {source + 1} uses Guitar NTR")
            if len(channel.patches) > 1:
                issues.append(f"source channel {source + 1} plays {len(channel.patches)} patches")
            channels.append(channel)

        sounding = {source for source in notes if source in by_source}
        cells = []
        for playing, chords in chord_cells(rules, sounding):
            cells.append([CHORD_TYPES[k] for k in chords])
            destinations = Counter(rule.destination + 1 for rule in rules if rule.source in playing)
            for destination, count in sorted(destinations.items()):
                if count > 1:
                    issues.append(f"{count} sources share Yamaha channel {destination} on {CHORD_TYPES[chords[0]]}")
        section = Section(name, start, end, (end - start) / bar, marker, slots, channels, cells, issues)
        if slots is not None and not section.fits:
            issues.append(f"{len(cells)} chord cells for {slots} target CV slots")
        sections.append(section)
    return Report(style.ppqn, (numerator, denominator), sections, sorted(style.warnings))


def format_patch(patch):
    return "/".join("-" if value is None else str(value) for value in patch)


def print_report(path, report):
    print(f"{path} | {report.ppqn} PPQN | {report.time_signature[0]}/{report.time_signature[1]}")
    for warning in report.warnings:
        print(f"  warning: {warning}")
    for section in report.sections:
        target = f"{section.target_marker}cv1-{section.cv_slots}" if section.target_marker else "unmapped"
        print(f"  {section.name} | ticks {section.start}-{section.end} | {section.bars:g} bars | "
              f"{len(section.cells)} chord cells -> {target}")
        for c in section.channels:
            route = (f"-> Yamaha {c.destination} {c.role} -> target {c.target_channel} {c.target_track}"
                     if c.destination else "-> unrouted")
            plays = "all chords" if len(c.plays_on) == len(CHORD_TYPES) else f"{len(c.plays_on)} chord types"
            print(f"    src {c.source:>2} {route} | {c.notes} notes | "
                  f"patch {', '.join(format_patch(p) for p in c.patches)} | {c.source_chord} | {plays}")
        if len(section.cells) > 1:
            for index, cell in enumerate(section.cells, 1):
                print(f"    cell {index}: {', '.join(cell)}")
        for issue in section.issues:
            print(f"    ! {issue}")


def summarize(reports):
    totals = Counter()
    issues = Counter()
    for report in reports:
        totals["styles"] += 1
        for section in report.sections:
            totals["sections"] += 1
            totals["sections fitting target CV slots"] += section.fits
            # Count each kind of issue once per section, with numbers and names generalised.
            kinds = {re.sub(r"(?<![A-Za-z])\d+", "#", re.sub(r"roots \S+|on \S+$", lambda m: m[0].split()[0] + " ...", issue))
                     for issue in section.issues}
            issues.update(kinds)
    print(dict(totals))
    for issue, count in issues.most_common(30):
        print(f"  {count:>7}  {issue}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Yamaha style file or collection directory")
    parser.add_argument("--json", type=Path, help="write the full report as JSON")
    parser.add_argument("--summary", action="store_true", help="print only collection totals")
    args = parser.parse_args()
    if not args.path.exists():
        parser.error(f"path does not exist: {args.path}")

    files = sorted(p for p in args.path.rglob("*") if p.is_file()) if args.path.is_dir() else [args.path]
    reports = {}
    failures = 0
    for path in files:
        data = path.read_bytes()
        if data[:4] != b"MThd" and path.suffix.lower() not in STYLE_SUFFIXES:
            continue
        try:
            reports[str(path)] = report = build_report(read_style(data))
        except StyleError as error:
            failures += 1
            print(f"{path}: StyleError: {error}")
            continue
        if not args.summary:
            print_report(path, report)
    if args.path.is_dir() or args.summary:
        summarize(reports.values())
    if args.json:
        with args.json.open("w", encoding="utf-8") as output:
            json.dump({path: asdict(report) for path, report in reports.items()}, output,
                      ensure_ascii=False, indent=1)
    return int(failures > 0 or not reports)


if __name__ == "__main__":
    raise SystemExit(main())
