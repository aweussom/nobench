# Songs with sharps come out too short

`/app` holds a style engine for Yamaha arranger-keyboard styles. `tools/` parses style files and exports them,
`_bench/engine_proto.py` plays a style over a chord chart or a song file and writes MIDI (its docstring has the usage),
and a C++ port of the same engine exists. The C++ is not included: fix the Python only. No real style files are
included; `tests/` shows how to build small ones in memory. Only the standard library is needed.

A song file with the line

    Verse: F#m7 | B7 | E

plays one bar of F major and stops. `G7#11 | C` gives one bar of G7, and in `C | D/F# | G` the last bar is missing and
the bass is wrong. Nothing is reported. The same chords given as a chart on the command line play correctly.

Song files must play the chords as written. Comments must keep working: `#` begins a comment at the start of a line
(indented or not) and after whitespace.
