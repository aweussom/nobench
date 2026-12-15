"""Check that the C++ engine (StyleEngine play) plays exactly what the Python prototype plays.

Usage:
    python -B -X utf8 _bench/engine_parity.py <repo root> <corpus folder> <work folder> [--styles 100] [--seed 1]

Why: rules are explored in _bench/engine_proto.py and then ported to engine/src/StyleModel.cpp.
The port is only trusted while both give the same output; this runs a random sample of styles,
every Main section over one chart that uses many chord types and roots (a slash chord and N.C.
included), and the example song (_bench/example-song.txt: intro, fills, ending), all with the
SInt setup.
Out: per style and section whether every channel event (notes, controllers, programs, bends,
in file order) matches, and the first difference when not.
"""
import argparse
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

CHART = "C Am Dm7 G7 Cmaj7 Fm6 Bb7 Ebmaj7 Abm7b5 Db9 F#dim7 B7sus4 E Asus4 D7b9 Gaug C/E N.C. F6/9 G7#11"
BPM = "100"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("corpus")
    parser.add_argument("work")
    parser.add_argument("--styles", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    root, work = Path(args.root).resolve(), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "_bench"))
    from midi_events import read_events
    from tools.export_style_model import export
    import json

    engine = root / "engine" / "build" / "StyleEngine_artefacts" / "Release" / "StyleEngine.exe"
    paths = sorted(p for p in Path(args.corpus).rglob("*") if p.suffix.lower() in {".sty", ".prs", ".sst", ".fps", ".pcs"})
    sample = random.Random(args.seed).sample(paths, min(args.styles, len(paths)))
    results = Counter()
    for path in sample:
        model = export(path.read_bytes(), path.name)
        model_path = work / "model.json"
        model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
        song = root / "_bench" / "example-song.txt"
        runs = [(section, ["play", section, CHART]) for section in
                [s["name"] for s in model["sections"] if s["name"].startswith("Main")]]
        if any(s["name"].startswith("Main") for s in model["sections"]):
            runs.append(("example song", ["song", str(song)]))
        for label, how in runs:
            cpp, py = work / "cpp.mid", work / "py.mid"
            for f in (cpp, py):
                f.unlink(missing_ok=True)
            run = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")
            command, *rest = how
            subprocess.run([str(engine), command, str(model_path), *rest, BPM, str(cpp), "--setup"], **run)
            proto_args = rest if command == "play" else rest      # the prototype takes the same arguments
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(root / "_bench" / "engine_proto.py"), str(root),
                            str(path), *proto_args, BPM, str(py), "--setup"], **run)
            if not cpp.exists() or not py.exists():
                results["failed to run"] += 1
                print(f"RUN FAILED  {path.relative_to(args.corpus)} {label} (cpp {cpp.exists()}, py {py.exists()})")
                continue
            a, b = read_events(cpp), read_events(py)
            norm = lambda evs: [(t, s, d if s & 0xF0 != 0x80 else d[:1]) for t, s, d in evs]
            a, b = norm(a), norm(b)
            if a == b:
                results["identical"] += 1
            else:
                results["different"] += 1
                k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                print(f"DIFFERENT  {path.relative_to(args.corpus)} {label}: {len(a)} vs {len(b)} events;"
                      f" first at {k}: {a[k] if k < len(a) else None} vs {b[k] if k < len(b) else None}")
    print(dict(results))


if __name__ == "__main__":
    main()
