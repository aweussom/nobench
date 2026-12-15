# The parity check never fails

`/app` holds a style engine for Yamaha arranger-keyboard styles. `tools/` parses style files and exports them,
`_bench/engine_proto.py` plays a style over a chord chart or a song file and writes MIDI (its docstring has the usage),
and a C++ port of the same engine exists. The C++ is not included: fix the Python only. No real style files are
included; `tests/` shows how to build small ones in memory. Only the standard library is needed.

`_bench/engine_parity.py` compares the C++ engine with the Python prototype and is meant to stop a bad change in an
automated check. Yesterday a change broke the C++ engine and the check was still green.

The script must exit with 0 only when every comparison ran and was equal. A difference, a run without output and a run
where either engine reports failure must all give a nonzero exit code, also when that engine left an output file.
`engine/build/.../StyleEngine.exe` does not exist here.
