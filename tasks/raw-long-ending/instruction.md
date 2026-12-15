# Ending A is a bar too long in five styles

`/app` holds a style engine for Yamaha arranger-keyboard styles. `tools/` parses style files and exports them,
`_bench/engine_proto.py` plays a style over a chord chart or a song file and writes MIDI (its docstring has the usage),
and a C++ port of the same engine exists. The C++ is not included: fix the Python only. No real style files are
included; `tests/` shows how to build small ones in memory. Only the standard library is needed.

In five older styles `tools/section_report.py` and the exported style model give `Ending A` one bar more than the
keyboard plays. The extra bar is a drum break that stands between `Ending A` and `Main B` in the file. It does not
appear anywhere in the report or the model.

`Ending A` must have its real length, and the break must be a section of its own in both, under the name the file
gives it. The mapping to the target keyboard for it is not decided; it needs none.
