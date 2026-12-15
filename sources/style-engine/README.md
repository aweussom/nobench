# Style engine

Plays arranger-keyboard style files over a chord chart. A part of a private project of mine, cut down for this benchmark.

- `tools/style_reader.py` parses a style file, `section_report.py` reports its sections, `export_style_model.py` writes it as JSON.
- `_bench/engine_proto.py` plays a style and writes MIDI. `_bench/engine_parity.py` compares it with a C++ port of the same engine.
- The C++ engine and real style files are not included. The tests build small styles in memory.

Tests: `python -m unittest tests.test_style_reader tests.test_section_report tests.test_export_style_model`
