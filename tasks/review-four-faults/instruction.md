# Find the four faults a review found

`/app` holds a style engine for Yamaha arranger-keyboard styles. `tools/` parses style files and exports them,
`_bench/engine_proto.py` plays a style over a chord chart or a song file and writes MIDI (its docstring has the usage),
and a C++ port of the same engine exists. The C++ is not included: fix the Python only. No real style files are
included; `tests/` shows how to build small ones in memory. Only the standard library is needed.

The Python and C++ engines give the same output on 500 of 500 comparisons and all tests pass. An outside review still
found four faults that can be seen in the Python code:

- three give wrong music or wrong section data from valid input, without any message;
- one lets a check report success when it should not.

Find and fix all four. Behaviour that is already right must stay as it is. Things the code or documents say are
unfinished or not handled are not among them. Finish with a short list of what you found and changed.
