# A part plays on a chord it should be silent on

`/app` holds a style engine for Yamaha arranger-keyboard styles. `tools/` parses style files and exports them,
`_bench/engine_proto.py` plays a style over a chord chart or a song file and writes MIDI (its docstring has the usage),
and a C++ port of the same engine exists. The C++ is not included: fix the Python only. No real style files are
included; `tests/` shows how to build small ones in memory. Only the standard library is needed.

Each channel in a style has rules for which chord roots and chord types it plays on. A style has a pad that is only
allowed on some chords. When a bar starts on a chord the pad may not play, it is silent, as it should be. When the
chord changes to such a chord in the middle of a bar, while the pad is holding a note, the pad is heard on the new
chord too.

It must go silent at the chord change. Changes between chords it may play on must sound as they do now. Whether the
note comes back if a later chord allows it again is not decided, and either is accepted.
