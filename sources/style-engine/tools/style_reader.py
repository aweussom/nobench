"""Inspect Yamaha style containers and validate their primary MIDI tracks."""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from struct import pack, unpack_from


STYLE_SUFFIXES = {".sty", ".prs", ".sst", ".fps", ".pcs", ".aus"}
TABLE_LENGTHS = {
    b"Ctab": {27, 31},
    b"Ctb2": {47, 51, 53, 57},
    b"Cntt": {2},
}
INVALID_MIDI_DATA = "channel data outside 0–127"
EXTRA_SECTIONS = {"Intro D", "Ending D"}


class StyleError(ValueError):
    pass


@dataclass(frozen=True)
class Chunk:
    tag: bytes
    start: int
    end: int

    @property
    def body(self):
        return self.start + 8


@dataclass(frozen=True)
class Event:
    tick: int
    status: int
    data: bytes
    meta_type: int | None = None
    offset: int = 0


@dataclass(frozen=True)
class ChannelRule:
    tag: bytes
    source: int
    destination: int | None
    source_chord: tuple[int, int] | None
    note_filter: bytes
    chord_filter: bytes
    registers: tuple[bytes, ...]  # NTR, NTT, high key, low/high note, RTR
    middle_range: tuple[int, ...]
    ntt_override: int | None
    raw: bytes

    @property
    def guitar_registers(self):
        if self.tag != b"Ctb2":
            return ()
        middle_low, middle_high = self.middle_range
        low, middle, high = self.registers
        registers = (("low", middle_low > 0, low), ("middle", True, middle),
                     ("high", middle_high < 127, high))
        return tuple(name for name, active, values in registers if active and values[0] == 2)


@dataclass(frozen=True)
class Style:
    data: bytes
    ppqn: int
    track: Chunk
    midi_end: int
    events: list[Event]
    groups: list[tuple[tuple[str, ...], list[ChannelRule]]]
    chunks: list[Chunk]
    warnings: set[str]
    trailing_bytes: bytes

    @property
    def markers(self):
        return [(event.tick, event.data.decode("latin1")) for event in self.events
                if event.meta_type == 0x06]

    @property
    def guitar_routes(self):
        routes = []
        for sections, rules in self.groups:
            for rule in rules:
                registers = rule.guitar_registers
                if registers:
                    routes.append((sections, rule.source + 1, rule.destination + 1, registers))
        return routes

    def smf(self):
        """Extract original event bytes with the measured length, for diagnostics."""
        track_data = self.data[self.track.body:self.midi_end]
        return self.data[:self.track.start + 4] + pack(">I", len(track_data)) + track_data


def chunk_at(data, offset):
    if offset + 8 > len(data):
        raise StyleError(f"incomplete chunk header at byte {offset}")
    tag, length = unpack_from(">4sI", data, offset)
    return Chunk(tag, offset, offset + 8 + length)


def read_vlq(data, offset, limit):
    value = 0
    for _ in range(4):
        if offset >= limit:
            break
        byte = data[offset]
        offset += 1
        value = (value << 7) | (byte & 0x7F)
        if byte < 0x80:
            return value, offset
    raise StyleError(f"invalid MIDI variable-length value at byte {offset}")


def read_track(data, offset, limit, warnings):
    events = []
    running_status = None
    tick = 0
    while offset < limit:
        event_offset = offset
        delta, offset = read_vlq(data, offset, limit)
        tick += delta
        if offset >= limit:
            break
        status = data[offset]
        if status >= 0x80:
            offset += 1
        elif running_status is None:
            raise StyleError(f"missing MIDI running status at byte {offset}")
        else:
            status = running_status

        meta_type = None
        if 0x80 <= status < 0xF0:
            running_status = status
            length = 1 if status >> 4 in (0xC, 0xD) else 2
        elif status in (0xFF, 0xF0, 0xF7):
            if status == 0xFF:
                if offset >= limit:
                    break
                meta_type = data[offset]
                offset += 1
            else:
                running_status = None
            length, offset = read_vlq(data, offset, limit)
        else:
            raise StyleError(f"unexpected MIDI status {status:#x} at byte {offset - 1}")

        end = offset + length
        if end > limit:
            raise StyleError(f"MIDI event exceeds input at byte {offset}")
        payload = data[offset:end]
        if status < 0xF0 and any(byte >= 0x80 for byte in payload):
            warnings.add(INVALID_MIDI_DATA)
        events.append(Event(tick, status, payload, meta_type, event_offset))
        offset = end
        if meta_type == 0x2F:
            if payload:
                raise StyleError(f"invalid End of Track at byte {offset}")
            return events, offset

    raise StyleError(f"missing MIDI End of Track before byte {limit}")


def read_channel_rule(tag, raw):
    if len(raw) not in TABLE_LENGTHS[tag] or raw[0] > 15:
        raise StyleError(f"invalid {tag!r} record (length {len(raw)})")
    if tag == b"Cntt":
        return ChannelRule(tag, raw[0], None, None, b"", b"", (), (), raw[1], raw)
    if not 8 <= raw[9] <= 15:
        raise StyleError(f"invalid {tag!r} destination channel {raw[9]}")
    if tag == b"Ctb2":
        registers = (raw[22:28], raw[28:34], raw[34:40])
        middle_range = tuple(raw[20:22])
    else:
        registers = (raw[20:26],)
        middle_range = ()
    return ChannelRule(tag, raw[0], raw[9], (raw[18], raw[19]), raw[11:13],
                       raw[13:18], registers, middle_range, None, raw)


def read_casm(data, offset, warnings):
    casm = chunk_at(data, offset)
    groups = []
    position = casm.body
    while data[position:position + 4] == b"CSEG":
        group = chunk_at(data, position)
        sections = chunk_at(data, group.body)
        if sections.tag != b"Sdec" or not sections.body < sections.end <= len(data):
            raise StyleError(f"missing or invalid Sdec at byte {group.body}")
        names = data[sections.body:sections.end].rstrip(b"\0").decode("latin1").split(",")
        if any(not name.strip() or not name.isprintable() for name in names):
            raise StyleError(f"invalid Sdec section names at byte {sections.body}")

        position = sections.end
        rules = []
        while data[position:position + 4] in TABLE_LENGTHS:
            table = chunk_at(data, position)
            if table.end > len(data):
                raise StyleError(f"truncated {table.tag!r} at byte {position}")
            rules.append(read_channel_rule(table.tag, data[table.body:table.end]))
            position = table.end
        if not any(rule.destination is not None for rule in rules):
            raise StyleError(f"CSEG at byte {group.start} has no channel tables")
        if group.end != position:
            warnings.add("CSEG length differs from structured data")
        groups.append((tuple(names), rules))

    if not groups:
        raise StyleError(f"CASM at byte {offset} has no CSEG records")
    if casm.end != position:
        warnings.add("CASM length differs from structured data")
    return Chunk(casm.tag, casm.start, position), groups


def read_zero_length_ots(data, chunk, warnings):
    position = chunk.body
    while data[position:position + 4] == b"MTrk":
        track = chunk_at(data, position)
        limit = track.end if track.end > track.body else len(data)
        if limit > len(data):
            raise StyleError(f"truncated OTS MTrk at byte {position}")
        _, position = read_track(data, track.body, limit, warnings)
        if track.end > track.body and position != track.end:
            raise StyleError(f"unexpected OTS End of Track at byte {position}")
    if position == chunk.body:
        raise StyleError(f"unrecognized empty OTSc at byte {chunk.start}")
    warnings.add("OTSc and nested MTrk use zero lengths")
    return Chunk(chunk.tag, chunk.start, position)


def read_style(data):
    header = chunk_at(data, 0)
    if header.tag != b"MThd" or not 14 <= header.end <= len(data):
        raise StyleError("missing or invalid MThd header")
    format_number, track_count, ppqn = unpack_from(">HHH", data, header.body)
    if (format_number, track_count) != (0, 1) or not 0 < ppqn < 0x8000:
        raise StyleError("expected format 0 with one track and PPQN timing")
    track = chunk_at(data, header.end)
    if track.tag != b"MTrk":
        raise StyleError(f"missing MTrk at byte {header.end}")

    # Read events through End of Track, then require a structured CASM there.
    # Never use raw occurrences of 'CASM' inside MIDI data to split a track.
    warnings = set()
    events, midi_end = read_track(data, track.body, len(data), warnings)
    if data[midi_end:midi_end + 4] != b"CASM":
        raise StyleError(f"missing CASM after MIDI End of Track at byte {midi_end}")
    if track.end != midi_end:
        warnings.add("MTrk length differs from End of Track")
    casm, groups = read_casm(data, midi_end, warnings)
    sections = {name for names, _ in groups for name in names}
    sections.update(event.data.decode("latin1") for event in events if event.meta_type == 0x06)
    warnings.update(f"extra Yamaha section: {name}" for name in sections & EXTRA_SECTIONS)

    chunks = [casm]
    position = casm.end
    tail = data[position:]
    if tail and data[casm.body:casm.end].endswith(tail):
        warnings.add("duplicate CASM suffix after container")
        return Style(data, ppqn, track, midi_end, events, groups, chunks, warnings, tail)
    while position < len(data):
        chunk = chunk_at(data, position)
        if not all(32 <= byte <= 126 for byte in chunk.tag) or chunk.end > len(data):
            raise StyleError(f"invalid or truncated {chunk.tag!r} at byte {position}")
        if chunk.tag == b"OTSc" and chunk.end == chunk.body:
            chunk = read_zero_length_ots(data, chunk, warnings)
        chunks.append(chunk)
        position = chunk.end
    return Style(data, ppqn, track, midi_end, events, groups, chunks, warnings, b"")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Yamaha style file or collection directory")
    parser.add_argument("--details", action="store_true", help="show per-file markers, guitar routes and warnings")
    args = parser.parse_args()

    if not args.path.exists():
        parser.error(f"path does not exist: {args.path}")
    files = sorted(args.path.rglob("*")) if args.path.is_dir() else [args.path]
    totals = Counter()
    stats = {name: Counter() for name in ("extensions", "ppqn", "versions", "tables", "chunks", "warnings", "skipped")}
    for path in files:
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        try:
            data = path.read_bytes()
            if data[:4] != b"MThd" and suffix not in STYLE_SUFFIXES:
                stats["skipped"][suffix] += 1
                continue
            style = read_style(data)
            guitar_routes = style.guitar_routes
            totals["styles"] += 1
            totals["styles with Guitar NTR"] += bool(guitar_routes)
            stats["extensions"][suffix] += 1
            stats["ppqn"][style.ppqn] += 1
            tags = {label for _, label in style.markers if label in {"SFF1", "SFF2"}}
            stats["versions"][", ".join(sorted(tags)) or "unmarked"] += 1
            stats["tables"].update((rule.tag.decode(), len(rule.raw)) for _, rules in style.groups for rule in rules)
            stats["chunks"].update(chunk.tag.decode("latin1") for chunk in style.chunks)
            stats["warnings"].update(style.warnings)
            totals["events"] += len(style.events)
            if args.details:
                print(f"{path} | {style.ppqn} PPQN | {len(style.events)} events | "
                      f"{style.markers} | {sorted(style.warnings)}")
                for sections, source, destination, registers in guitar_routes:
                    print(f"  Guitar NTR {source}->{destination} | {', '.join(sections)} | {', '.join(registers)}")
        except (OSError, StyleError) as error:
            totals["failures"] += 1
            print(f"{path}: {type(error).__name__}: {error}")

    print(dict(totals))
    for name, values in stats.items():
        print(f"{name}: {dict(values.most_common())}")
    return int(totals["failures"] > 0 or not totals["styles"])


if __name__ == "__main__":
    raise SystemExit(main())
