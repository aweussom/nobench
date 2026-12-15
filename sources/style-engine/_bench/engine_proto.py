"""First prototype of the style engine: one Yamaha section played over a chord chart, to MIDI.

Usage:
    python -B -X utf8 _bench/engine_proto.py <repo root> <style> <song.txt> <bpm> <out.mid> [--no-effects]
    python -B -X utf8 _bench/engine_proto.py <repo root> <style> "<section>" "<chords, one per bar>" <bpm> <out.mid> [--no-effects]
    e.g. ... "Main A" "C Am F G7 C Cm C7 Cmaj7 Dm7 G7 Csus4 C" 81 proto.mid

A song file has one part per line (see parse_song): `Intro: C`, `Verse: C | G | Am F | G7`,
`Chorus [fill=none]: F | G`, `Outro: C`; or by section: `Main B: F | G`, `Ending A: C`. The second form plays one section with no fills.

--no-effects drops MegaVoice effect notes (96 and up on Guitar NTR registers). A plug-in guitar
would otherwise play them as notes; translating them is per instrument.

Why: the engine is explored in Python first. This is the smallest engine
that can be compared against JJazzLab and later against
captures from a keyboard: it shows which of our guesses about the Yamaha rules hold.

What it does, from the documented CASM fields only (Sørensen, Wierzba/Bedesem):
- A song's parts get their sections from their roles (resolve_parts: verse 1 Main A, verse 2 B,
  chorus C, last chorus D, ...) and are planned into slots (plan_song): Intro and Ending play
  once at their own length, a Main part loops its section from the top for as many bars as the
  part has, and its last bar plays the fill into the next Main part, also on the same variation. The chord sounding at a note's
  start decides how that note is transposed; a note never sounds past its slot.
- Per source channel, the CASM rule of the section gives the destination channel, the source
  chord, the chord and root mute masks and, per register, NTR, NTT, high key and note limits.
- NTR Root Trans moves the phrase by the root interval; roots above the high key go down an
  octave. NTR Root Fixed keeps each note as close to its written pitch as possible.
- NTT Bypass keeps pitch classes. NTT Melody maps scale degrees of the source chord's scale
  to the target chord's scale. NTT Chord maps notes onto the target chord's tones.
The chord scales and the degree mapping are our own music-theory guesses, not Yamaha's.
- Destination channels 9 and 10 (Rhythm 1/2) are never transposed.
- RTR at a chord change, for a note still sounding: Stop ends it; Pitch Shift and Retrigger end
  it and start the note mapped to the new chord; "to Root" variants start the new chord's root
  nearest the old pitch. A pitch shift is rendered as a new note, not as pitch bend.
- Guitar NTR, from Sørensen's documented note codes: C is the root and C# the fifth (bass
  notes), D, E, F, G, A and B pick strings 6 to 1 of a guitar grip for the target chord. The
  grip is our own: standard tuning, first position, the chord's root on the lowest sounding
  string, every chord tone present where six strings allow. A code on a string the grip does not
  play is dropped. Each octave above the lowest code octave of the channel moves the grip up an
  octave, a stand-in for a higher neck position. Codes from 96 up are MegaVoice effect notes and
  pass unchanged. All-Purpose, Stroke and Arpeggio are treated alike.
Not handled: the Note Generator RTR, slash chords, the bass flag, Cntt, and Ctb2 register
splits beyond picking the register by the middle range.
"""
import bisect
import sys
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

# Chord types in CASM bit order (0..33). Intervals above the root; our own table.
CHORDS = [
    ("Maj", (0, 4, 7)), ("Maj6", (0, 4, 7, 9)), ("Maj7", (0, 4, 7, 11)), ("Maj7#11", (0, 4, 7, 11, 6)),
    ("Maj(9)", (0, 4, 7, 2)), ("Maj7(9)", (0, 4, 7, 11, 2)), ("Maj6(9)", (0, 4, 7, 9, 2)), ("aug", (0, 4, 8)),
    ("min", (0, 3, 7)), ("min6", (0, 3, 7, 9)), ("min7", (0, 3, 7, 10)), ("m7b5", (0, 3, 6, 10)),
    ("min(9)", (0, 3, 7, 2)), ("min7(9)", (0, 3, 7, 10, 2)), ("min7(11)", (0, 3, 7, 10, 5)), ("minMaj7", (0, 3, 7, 11)),
    ("minMaj7(9)", (0, 3, 7, 11, 2)), ("dim", (0, 3, 6)), ("dim7", (0, 3, 6, 9)), ("7th", (0, 4, 7, 10)),
    ("7sus4", (0, 5, 7, 10)), ("7b5", (0, 4, 6, 10)), ("7(9)", (0, 4, 7, 10, 2)), ("7#11", (0, 4, 7, 10, 6)),
    ("7(13)", (0, 4, 7, 10, 9)), ("7(b9)", (0, 4, 7, 10, 1)), ("7(b13)", (0, 4, 7, 10, 8)), ("7(#9)", (0, 4, 7, 10, 3)),
    ("Maj7aug", (0, 4, 8, 11)), ("7aug", (0, 4, 8, 10)), ("1+8", (0,)), ("1+5", (0, 7)),
    ("sus4", (0, 5, 7)), ("1+2+5", (0, 2, 7)),
]
SYMBOLS = {"": 0, "6": 1, "maj7": 2, "M7": 2, "add9": 4, "aug": 7, "+": 7, "m": 8, "m6": 9, "m7": 10, "m7b5": 11,
           "madd9": 12, "m9": 13, "mmaj7": 15, "dim": 17, "dim7": 18, "7": 19, "7sus4": 20, "7b5": 21, "9": 22,
           "13": 24, "7b9": 25, "7#9": 27, "sus4": 32, "sus": 32, "5": 31,
           "maj7#11": 3, "maj9": 5, "M9": 5, "6/9": 6, "69": 6, "m11": 14, "mmaj9": 16, "7#11": 23,
           "7b13": 26, "maj7#5": 28, "7#5": 29, "aug7": 29, "1": 30, "sus2": 33}
# Every CASM chord type 0..33 has a symbol (2026-12-13); C++ parseChord has the same table.
ROOTS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7,
         "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


NO_CHORD = (-1, -1, -1)
HOLD = None


def parse_chord(text):
    """'F#m7' -> (root 0..11, CASM chord type 0..33, bass -1); 'C/G' -> (0, 0, 7): C major with
    G in the bass; 'N.C.' (no chord) -> NO_CHORD: the drums go on, every other part is silent, as
    a keyboard's Stop Accompaniment; '.' -> HOLD: the chord before goes on (a beat with no change).
    """
    if text == ".":
        return HOLD
    if text.upper().rstrip(".") in ("N.C", "NC"):
        return NO_CHORD
    text, _, bass_text = text.replace("6/9", "69").partition("/")     # 6/9 is a chord, not a slash
    root = text[:2] if text[:2] in ROOTS else text[:1]
    if root not in ROOTS or text[len(root):] not in SYMBOLS or (bass_text and bass_text not in ROOTS):
        raise SystemExit(f"unknown chord {text + ('/' + bass_text if bass_text else '')!r}")
    bass = ROOTS[bass_text] if bass_text else -1
    return ROOTS[root], SYMBOLS[text[len(root):]], -1 if bass == ROOTS[root] else bass


def scale(chord_type):
    """Seven scale degrees (semitones above the root) implied by a chord type.

    Start from major (Ionian) and let the chord's own 3rd, 5th, 7th/6th, 9th, 11th and 13th
    replace the scale's. A triad keeps a major 7th if major, a minor 7th if minor (Dorian).
    """
    tones = set(CHORDS[chord_type][1])
    degrees = [0, 2, 4, 5, 7, 9, 11]
    if 3 in tones and 4 not in tones:
        degrees[2] = 3
        degrees[6] = 10
        degrees[5] = 9
    if 5 in tones and 4 not in tones and 3 not in tones:
        degrees[2] = 5      # sus: the 4th stands in for the 3rd
        degrees[3] = 5
    for fifth in (6, 8):
        if fifth in tones and 7 not in tones:
            degrees[4] = fifth
    if 10 in tones:
        degrees[6] = 10
    if 11 in tones:
        degrees[6] = 11
    if 9 in tones and 10 not in tones and 11 not in tones:
        degrees[5] = 9
    if chord_type == 18:    # dim7: the 6th is the diminished 7th
        degrees[5], degrees[6] = 9, 9
    for nine in (1, 3):
        if nine in tones and 4 in tones:
            degrees[1] = nine
    if 6 in tones and 7 in tones:
        degrees[3] = 6
    if 8 in tones and 7 in tones:
        degrees[5] = 8
    return degrees


def nearest(pitch_class, target):
    """The pitch nearest `target` (a MIDI note) with the given pitch class."""
    return target + ((pitch_class - target + 6) % 12) - 6


def map_note(note, rule_register, source, target):
    """One written note mapped from the source chord to the target chord."""
    ntr, ntt, high_key, low, high = rule_register[0], rule_register[1] & 0x7F, rule_register[2], rule_register[3], rule_register[4]
    s_root, s_type = source
    t_root, t_type = target[0], target[1]
    rel = (note - s_root) % 12                      # interval above the source root
    if ntt == 0:                                    # Bypass: pitch class unchanged relative to the root
        new_rel = rel
    else:
        s_scale, t_scale = scale(s_type), scale(t_type)
        if rel in s_scale:
            degree, alter = s_scale.index(rel), 0
        else:                                       # chromatic note: nearest scale degree below, plus the step
            degree = max(i for i, d in enumerate(s_scale) if d < rel)
            alter = rel - s_scale[degree]
        if ntt == 1:                                # Melody: degree for degree
            new_rel = (t_scale[degree] + alter) % 12
        else:                                       # Chord: onto the nearest target chord tone
            tones = CHORDS[t_type][1]
            wanted = t_scale[degree] + alter
            new_rel = min(tones, key=lambda t: (min((t - wanted) % 12, (wanted - t) % 12), t))
    if ntr == 0:                                    # Root Trans
        shift = (t_root - s_root) % 12
        if t_root > high_key:
            shift -= 12
        pitch = note - rel + shift + new_rel
    else:                                           # Root Fixed (and Guitar, not modelled)
        pitch = nearest((t_root + new_rel) % 12, note)
    while pitch < low:
        pitch += 12
    while pitch > high:
        pitch -= 12
    return pitch


TUNING = (40, 45, 50, 55, 59, 64)      # strings 6..1: E2 A2 D3 G3 B3 E4
STRING_CODES = {2: 0, 4: 1, 5: 2, 7: 3, 9: 4, 11: 5}   # D E F G A B -> index into TUNING (string 6..1)
_grips = {}


def grip(root, chord_type):
    """Six-string grip for a chord: a fret (or None for not played) per string, 6 to 1.

    Our own search, not a Yamaha table: frets 0-4 plus barre positions up to fret 5, the lowest
    played string carries the root, no gaps between played strings, and the grip must hold every
    chord tone (five-tone chords may leave out the fifth). Then the lowest position wins; ties go to more chord tones, more strings,
    open strings and a smaller stretch.
    """
    key = (root, chord_type)
    if key in _grips:
        return _grips[key]
    intervals = CHORDS[chord_type][1]
    tones = {(root + i) % 12 for i in intervals}
    needed = {(root + i) % 12 for i in intervals if len(intervals) < 5 or i != 7}
    best, best_score = None, None
    for base in range(0, 6):                    # lowest fretted position considered
        options = []
        for open_pitch in TUNING:
            frets = [f for f in ([0] if base == 0 else []) + list(range(max(base, 1), base + 4))
                     if (open_pitch + f) % 12 in tones]
            options.append(frets + [None])
        def walk(index, chosen):
            nonlocal best, best_score
            if index == 6:
                played = [i for i, f in enumerate(chosen) if f is not None]
                if len(played) < 3 or played != list(range(played[0], played[-1] + 1)):
                    return
                if (TUNING[played[0]] + chosen[played[0]]) % 12 != root:
                    return
                pitches = {(TUNING[i] + chosen[i]) % 12 for i in played}
                fretted = [chosen[i] for i in played if chosen[i] > 0]
                span = max(fretted) - min(fretted) if fretted else 0
                if span > 3:
                    return
                score = (needed <= pitches, -max(fretted, default=0),
                         len(pitches), len(played), sum(1 for i in played if chosen[i] == 0), -span)
                if best_score is None or score > best_score:
                    best, best_score = tuple(chosen), score
                return
            for f in options[index]:
                walk(index + 1, chosen + [f])
        walk(0, [])
    _grips[key] = best
    return best


def guitar_note(note, target, base_octave):
    """A Guitar NTR code note -> the sounding pitch for the target chord, or None if not played."""
    if note >= 96:
        return note                                 # MegaVoice effect note
    root, chord_type = target[0], target[1]
    frets = grip(root, chord_type)
    shift = 12 * (note // 12 - base_octave)
    played = [i for i, f in enumerate(frets) if f is not None]
    bass = TUNING[played[0]] + frets[played[0]]
    code = note % 12
    if code == 0:
        return bass + shift
    if code == 1:                                   # fifth: on the string below the root if any
        fifth = (root + (6 if 6 in CHORDS[chord_type][1] and 7 not in CHORDS[chord_type][1] else 7)) % 12
        below = bass - ((bass - fifth) % 12)
        return (below if below >= TUNING[0] else below + 12) + shift
    string = STRING_CODES.get(code)
    if string is None or frets[string] is None:
        return None
    return TUNING[string] + frets[string] + shift


def vlq(n):
    out = [n & 0x7F]
    while n > 127:
        n >>= 7
        out.insert(0, (n & 0x7F) | 0x80)
    return bytes(out)


def event_order(status):
    """At one tick: note-offs first, then controllers, programs and bends, then note-ons, so a
    sound or a controller is set before the note it is meant for. The C++ engine sorts alike."""
    kind = status & 0xF0
    return 0 if kind == 0x80 else 2 if kind == 0x90 else 1


def write_smf(path, ppqn, bpm, events, numerator=4, denominator=4):
    """events: (tick, status, data bytes); written as SMF type 0 with tempo and time signature."""
    body = bytearray(b"\x00\xff\x51\x03" + round(60_000_000 / bpm).to_bytes(3, "big"))
    body += b"\x00\xff\x58\x04" + bytes([numerator, denominator.bit_length() - 1, 24, 8])
    last = 0
    for tick, status, data in sorted(events, key=lambda e: (e[0], event_order(e[1]))):
        body += vlq(tick - last) + bytes([status]) + data
        last = tick
    body += b"\x00\xff\x2f\x00"
    Path(path).write_bytes(b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big") + (1).to_bytes(2, "big")
                           + ppqn.to_bytes(2, "big") + b"MTrk" + len(body).to_bytes(4, "big") + bytes(body))


# Rest values for controllers a section may move: set back at a new slot when SInt does not
# set them. Controllers not listed here and not in SInt are left as they are.
REST = {1: 0, 2: 0, 4: 0, 11: 127, 64: 0, 65: 0, 66: 0, 67: 0, 71: 64, 72: 64, 73: 64, 74: 64}


def remember(state, status, data):
    """Notes a channel event in a state {(channel, key): value}: a controller under its number,
    a program under "program", a bend under "bend"."""
    channel, kind = status & 0x0F, status & 0xF0
    if kind == 0xB0:
        state[channel, data[0]] = data[1]
    elif kind == 0xC0:
        state[channel, "program"] = data[0]
    elif kind == 0xE0:
        state[channel, "bend"] = (data[0], data[1])


def reset_events(current, baseline):
    """The events that set back what `current` has different from `baseline` (SInt, or the rest
    values), in a fixed order: bank and program first, then controllers by number, then bend.
    `current` is updated to match. Out: [(status, data bytes)]."""
    out = []
    def wanted(channel, key):
        if (channel, key) in baseline:
            return baseline[channel, key]
        if key == "bend":
            return (0, 64)
        return REST.get(key)
    program_channels = sorted({ch for (ch, key), value in current.items()
                               if key in (0, 32, "program") and value != wanted(ch, key) and wanted(ch, key) is not None})
    for ch in program_channels:
        for key in (0, 32, "program"):
            value = wanted(ch, key)
            if value is not None:
                out.append((0xC0 | ch, bytes([value])) if key == "program" else (0xB0 | ch, bytes([key, value])))
                current[ch, key] = value
    for (ch, key) in sorted((k for k in current if k[1] not in (0, 32, "program", "bend")), key=lambda k: (k[0], k[1])):
        value = wanted(ch, key)
        if value is not None and current[ch, key] != value:
            out.append((0xB0 | ch, bytes([key, value])))
            current[ch, key] = value
    for (ch, key) in sorted(k for k in current if k[1] == "bend"):
        if current[ch, key] != wanted(ch, key):
            out.append((0xE0 | ch, bytes(wanted(ch, key))))
            current[ch, key] = wanted(ch, key)
    return out


def parse_song(text):
    """A song file -> [{"name", "bars": [[chord, ...] per bar], "fill"}] in order.

    One part per line: `Verse: C | G | Am F | | G7` or `Main A: ...`, with `#` comments. A part is
    named by its role (resolve_parts picks the variation) or by a style section. `|` separates bars; the
    chords of a bar share it evenly; an empty bar holds the chord before it. `[fill=none]`,
    `[fill=BB]` or `[fill=break]` after the section name overrides the fill at the end of that part.
    `[loop=2]` restarts a Main from its first bar every 2 bars (the keyboards' newer variation
    reset): an 8-bar Main then plays only its first two bars.
    """
    parts = []
    for raw in text.splitlines():
        line = raw.split("#")[0].strip()
        if not line:
            continue
        head, colon, body = line.partition(":")
        if not colon:
            raise SystemExit(f"expected '<section>: <bars>', got {raw!r}")
        name, _, options = head.partition("[")
        fill, loop = None, 0
        for option in options.rstrip("]").split():
            key, _, value = option.partition("=")
            if key == "fill" and value:
                fill = value
            elif key == "loop" and value.isdigit() and int(value) > 0:
                loop = int(value)
            else:
                raise SystemExit(f"unknown option {option!r} in {raw!r}")
        bars = [[parse_chord(c) for c in bar.split()] for bar in body.split("|")] if body.strip() else []
        parts.append({"name": name.strip(), "bars": bars, "fill": fill, "loop": loop})
    return parts


PART_KINDS = {
    "intro": "intro", "verse": "verse", "vers": "verse", "pre-chorus": "pre-chorus", "prechorus": "pre-chorus",
    "pre-refreng": "pre-chorus", "chorus": "chorus", "refreng": "chorus", "bridge": "bridge", "bro": "bridge",
    "outro": "outro", "avslutning": "outro",
}


def part_kind(name):
    """A song part's kind from its name, "Vers 2" -> "verse"; None for a custom part."""
    words = name.lower().split()
    while words and words[-1].isdigit():
        words.pop()
    return PART_KINDS.get(" ".join(words))


def pick(prefix, letter, sections):
    """The section `prefix letter`, or the nearest letter the style has: lower first, then higher."""
    order = "ABCD"
    at = order.index(letter)
    for candidate in [order[i] for i in range(at, -1, -1)] + list(order[at + 1:]):
        if f"{prefix} {candidate}" in sections:
            return f"{prefix} {candidate}"
    raise SystemExit(f"the style has no {prefix} section")


def resolve_parts(parts, sections):
    """Gives each part the style section it plays (decided with the user 2026-12-13).

    A part named after a style section ("Main C", "Intro B") plays that section. A part named by
    its role in the song gets a default that builds through the song: Intro -> Intro A; the first
    Verse -> Main A, later verses Main B; Pre-chorus -> Main B; Chorus -> Main C, the last of two
    or more Main D; Bridge -> Main D, or Main C when the last chorus has D; Outro -> the Ending
    after the last Main (A/B -> Ending A, C -> B, D -> C). Any other name is a custom part on
    Main A. A missing variation falls back to the nearest the style has, lower first.
    """
    kinds = [None if p["name"] in sections else part_kind(p["name"]) for p in parts]
    choruses = [i for i, kind in enumerate(kinds) if kind == "chorus"]
    verses_seen, last_main = 0, "A"
    for index, (part, kind) in enumerate(zip(parts, kinds)):
        if part["name"] in sections:
            section = part["name"]
        elif kind == "intro":
            section = pick("Intro", "A", sections)
        elif kind == "outro":
            section = pick("Ending", {"A": "A", "B": "A", "C": "B", "D": "C"}[last_main], sections)
        else:
            if kind == "verse":
                verses_seen += 1
                letter = "A" if verses_seen == 1 else "B"
            elif kind == "pre-chorus":
                letter = "B"
            elif kind == "chorus":
                letter = "D" if len(choruses) > 1 and index == choruses[-1] else "C"
            elif kind == "bridge":
                letter = "C" if len(choruses) > 1 else "D"
            else:
                letter = "A"
            section = pick("Main", letter, sections)
        if section.startswith("Main"):
            last_main = section[-1]
        part["section"] = section
    return parts


def plan_song(parts, lengths, bar):
    """Which section plays when, and the chord timeline.

    In: the parsed song with each part's section (resolve_parts), each style section's length in
    ticks, ticks per bar.
    Out: slots [(section, start, span)], chord changes [(tick, chord)] and the song's length.
    Intro and Ending last as long as the section, whatever the part gives. A Main part lasts its
    bars and loops its section from the top. When another Main part follows, even on the same
    variation, the last bar becomes Fill In XX into it, XX being the next part's variation (or the
    part's fill option); a fill the style lacks is skipped.
    """
    slots, changes, now = [], [], 0
    for index, part in enumerate(parts):
        name = part["section"]
        if name not in lengths:
            raise SystemExit(f"the style has no section {name!r}; it has {sorted(lengths)}")
        ends = name.startswith(("Intro", "Ending"))
        span = lengths[name] if ends else len(part["bars"]) * bar
        if span <= 0:
            raise SystemExit(f"part {part['name']!r} has no bars")
        for number, chords in enumerate(part["bars"]):
            if number * bar >= span:
                break
            for k, chord in enumerate(chords):
                if chord is not HOLD:
                    changes.append((now + number * bar + k * bar // len(chords), chord))
        loop = part.get("loop", 0) * bar if name.startswith("Main") else 0
        fill = None
        following = parts[index + 1]["section"] if index + 1 < len(parts) else None
        if name.startswith("Main") and following is not None:
            option = part["fill"]
            if option == "break":
                fill = "Fill In BA"
            elif option and option != "none":
                fill = "Fill In " + option.upper()
            elif option is None and following.startswith("Main"):
                fill = "Fill In " + following[-1] * 2
        if fill in lengths and lengths[fill] < span:
            slots += [(name, now, span - lengths[fill], loop), (fill, now + span - lengths[fill], lengths[fill], 0)]
        else:
            slots.append((name, now, span, loop))
        now += span
    if not changes:
        raise SystemExit("the song has no chords")
    if changes[0][0] > 0:
        changes.insert(0, (0, changes[0][1]))      # an intro without chords plays the first chord given
    return slots, changes, now


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    effects = "--no-effects" not in sys.argv
    with_setup = "--setup" in sys.argv
    if len(args) == 6:
        root, style_path, section, chart, bpm, out = args
        song = [{"name": section, "section": section, "bars": [[parse_chord(c)] for c in chart.split()], "fill": "none"}]
        if song[0]["bars"] and song[0]["bars"][0] == [HOLD]:
            raise SystemExit("the chart cannot start with '.'")
    elif len(args) == 5:
        root, style_path, song_path, bpm, out = args
        song = parse_song(Path(song_path).read_text(encoding="utf-8"))
    else:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(Path(root) / "tools"))
    sys.path.insert(0, str(Path(root)))
    from style_reader import read_style
    from section_report import rules_for, section_intervals, time_signature
    from tools.export_style_model import export

    style = read_style(Path(style_path).read_bytes())
    model = export(Path(style_path).read_bytes(), Path(style_path).name)
    model_sections = {s["name"]: s for s in model["sections"]}
    spans = {name: (start, end) for name, start, end in section_intervals(style)}
    numerator, denominator = time_signature(style)
    bar = style.ppqn * 4 * numerator // denominator
    lengths = {name: end - start for name, (start, end) in spans.items() if name != "SInt"}
    if len(args) == 5:
        resolve_parts(song, set(lengths))
    slots, changes, total = plan_song(song, lengths, bar)
    change_ticks = [tick for tick, _ in changes]

    def chord_at(tick):
        return changes[bisect.bisect_right(change_ticks, tick) - 1][1]

    # The channel state a section starts from: the SInt setup (section_report's rule), plus the
    # rest values of controllers a section moves. At each new slot, whatever the slot before left
    # different from it is set back, so a Main's program change or a swell does not leak on.
    # SInt is setup only: some styles have notes in it (Slow Waltz 2950), which are not played.
    setup = [(status, data) for _, status, *data in model["setup"] if status & 0xF0 in (0xB0, 0xC0, 0xD0, 0xE0)]
    baseline, current = {}, {}
    for status, data in setup:
        remember(baseline, status, data)
    out_events, skipped, note_count = [], 0, 0
    if with_setup:
        out_events += [(0, status, bytes(data)) for status, data in setup]
    for slot_index, (section, slot_start, span, loop) in enumerate(slots):
        if slot_index > 0:
            out_events += [(slot_start, status, data) for status, data in reset_events(current, baseline)]
        start, end = spans[section]
        length = min(end - start, loop) if loop else end - start     # a variation reset loops sooner
        rules = {rule.source: rule for rule in rules_for(style, section) or []}
        # Notes as the style model pairs them (first on is ended first; a note still sounding at
        # the section end is closed there), so the prototype and the C++ engine read the same notes.
        notes = [(on, on + duration, channel, note, velocity)
                 for on, channel, note, velocity, duration in model_sections[section]["notes"]]
        others = model_sections[section]["events"]

        def register_for(rule, note):
            if rule.tag == b"Ctb2" and rule.middle_range:
                low_mid, high_mid = rule.middle_range
                return rule.registers[0 if note < low_mid else 2 if note > high_mid else 1]
            return rule.registers[0]

        base_octaves = {}                               # (channel, register) -> lowest code octave
        for on, off, channel, note, velocity in notes:
            rule = rules.get(channel)
            if rule and note < 96 and register_for(rule, note)[0] == 2:
                key = (channel, register_for(rule, note))
                base_octaves[key] = min(base_octaves.get(key, 10), note // 12)

        def plays_bass(rule, note):
            """True for a note that takes a slash chord's bass: every note of the Bass part
            (destination 11) and of a register with the NTT bass flag, and Guitar NTR's bass
            codes (C root, C# fifth). The user's rule (2026-12-13): on C/G such a note plays G,
            only G, so slash chords in a row force a bass line."""
            register = register_for(rule, note)
            return (rule.destination == 10 or register[1] & 0x80
                    or (register[0] == 2 and note < 96 and note % 12 in (0, 1)))

        def pitch_for(rule, note, target):
            if rule.destination in (8, 9):                 # Rhythm 1/2: never transposed
                return note
            register = register_for(rule, note)
            if register[0] == 2:
                pitch = guitar_note(note, target, base_octaves.get((rule.source, register), note // 12))
            else:
                pitch = map_note(note, register, rule.source_chord, target)
            if pitch is not None and target[2] >= 0 and plays_bass(rule, note):
                pitch = nearest(target[2], pitch)          # slash chord: the bass note, nearest the pattern's pitch
            return pitch

        def heard(rule, target):
            """False when the rule's channel is silent on this chord: no chord (all but the
            drums), or the chord type or root muted by the CASM masks."""
            if target == NO_CHORD:
                return rule.destination in (8, 9)
            return bool(int.from_bytes(rule.chord_filter, "big") >> target[1] & 1
                        and int.from_bytes(rule.note_filter, "big") >> target[0] & 1)

        slot_end = slot_start + span
        for loop_start in range(slot_start, slot_end, length):
            # Controllers, programs and bends, routed like the notes and silent when they are.
            for on, status, *data in others:
                tick = loop_start + on
                if status >= 0xF0 or tick >= slot_end or on >= length:
                    continue
                rule = rules.get(status & 0x0F)
                if rule is None or not heard(rule, chord_at(tick)):
                    continue
                routed = (status & 0xF0) | rule.destination
                out_events.append((tick, routed, bytes(data)))
                remember(current, routed, data)
            for on, off, channel, note, velocity in notes:
                tick = loop_start + on
                if tick >= slot_end or on >= length:
                    continue
                note_end = min(loop_start + off, loop_start + length, slot_end)
                rule = rules.get(channel)
                if rule is None:
                    skipped += 1
                    continue
                target = chord_at(tick)
                if not heard(rule, target):
                    continue                            # no chord, or muted on this chord type or root
                pitch = pitch_for(rule, note, target)
                if pitch is None:
                    continue                            # a guitar string the grip does not play
                if not effects and note >= 96 and register_for(rule, note)[0] == 2:
                    continue
                destination = rule.destination
                moves = [c for c in change_ticks if tick < c < note_end and chord_at(c) != chord_at(c - 1)]
                out_events.append((tick, 0x90 | destination, bytes([pitch, velocity])))
                note_count += 1
                out_events.append((moves[0] if moves else note_end, 0x80 | destination, bytes([pitch, 0])))
                rtr = register_for(rule, note)[5]
                for index, move in enumerate(moves):    # the note is still sounding at a chord change
                    if rtr == 0 or rtr == 5 or rule.destination in (8, 9):
                        break
                    new_target = chord_at(move)
                    if new_target == NO_CHORD:
                        break                           # the accompaniment stops here
                    if rtr in (1, 3):
                        new_pitch = pitch_for(rule, note, new_target)
                    else:
                        new_pitch = nearest(new_target[2] if new_target[2] >= 0 and plays_bass(rule, note) else new_target[0], pitch)
                    if new_pitch is None:
                        break
                    following = moves[index + 1] if index + 1 < len(moves) else note_end
                    out_events.append((move, 0x90 | destination, bytes([new_pitch, velocity])))
                    note_count += 1
                    out_events.append((following, 0x80 | destination, bytes([new_pitch, 0])))
                    pitch = new_pitch
    write_smf(out, style.ppqn, float(bpm), out_events, numerator, denominator)
    plan = ", ".join(f"{name} {span / bar:g}" + (f" (loop {loop // bar})" if loop else "") for name, _, span, loop in slots)
    print(f"{total / bar:g} bars: {plan}; {note_count} notes, {len(out_events) - 2 * note_count} other events, {skipped} without a CASM rule; wrote {out}")


if __name__ == "__main__":
    main()
