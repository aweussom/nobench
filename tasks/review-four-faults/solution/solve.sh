#!/bin/bash
# The owner's fix: the Python part of commit d94ff3a that belongs to this task.
cd /app
patch -p1 <<'STYLE_PATCH'
diff --git a/_bench/engine_proto.py b/_bench/engine_proto.py
--- a/_bench/engine_proto.py
+++ b/_bench/engine_proto.py
@@ -43,6 +43,7 @@ Not handled: the Note Generator RTR, slash chords, the bass flag, Cntt, and Ctb2
 splits beyond picking the register by the middle range.
 """
 import bisect
+import re
 import sys
 from pathlib import Path
 
@@ -317,6 +318,15 @@ def reset_events(current, baseline):
     return out
 
 
+def strip_comment(raw):
+    """A song line without its comment, stripped.
+    Why: `#` is also the sharp sign (F#m7, D/F#), so it starts a comment only at the start of the
+    line or after whitespace; no chord symbol begins with `#`. Splitting on every `#` turned
+    `F#m7 | B7 | E` into one bar of F (code review 2026-12-14).
+    In: one line of a song file. Out: the text before the comment."""
+    return re.split(r"(?:^|\s)#", raw, maxsplit=1)[0].strip()
+
+
 def parse_song(text):
     """A song file -> [{"name", "bars": [[chord, ...] per bar], "fill"}] in order.
 
@@ -329,7 +339,7 @@ def parse_song(text):
     """
     parts = []
     for raw in text.splitlines():
-        line = raw.split("#")[0].strip()
+        line = strip_comment(raw)
         if not line:
             continue
         head, colon, body = line.partition(":")
STYLE_PATCH
patch -p1 <<'STYLE_PATCH'
diff --git a/_bench/engine_proto.py b/_bench/engine_proto.py
--- a/_bench/engine_proto.py
+++ b/_bench/engine_proto.py
@@ -603,8 +613,9 @@ def main():
                     if rtr == 0 or rtr == 5 or rule.destination in (8, 9):
                         break
                     new_target = chord_at(move)
-                    if new_target == NO_CHORD:
-                        break                           # the accompaniment stops here
+                    if not heard(rule, new_target):
+                        break                           # no chord, or this chord muted by the masks: the note
+                                                        # stops (whether a later allowed chord resumes it: keyboard capture)
                     if rtr in (1, 3):
                         new_pitch = pitch_for(rule, note, new_target)
                     else:
STYLE_PATCH
patch -p1 <<'STYLE_PATCH'
diff --git a/tools/section_report.py b/tools/section_report.py
--- a/tools/section_report.py
+++ b/tools/section_report.py
@@ -50,7 +50,10 @@ ELEMENTS = {
     **{f"Intro {x}": (f"i{i}", 2) for i, x in enumerate("ABC", 1)},
     **{f"Ending {x}": (f"e{i}", 2) for i, x in enumerate("ABC", 1)},
 }
-SECTION_NAMES = set(ELEMENTS) | {"Intro D", "Ending D"}
+# Break AA (five older styles, between Ending A and Main B) is its own section; it has no target
+# element until its mapping is decided. Leaving it out stretched Ending A by a bar (code review
+# 2026-12-14).
+SECTION_NAMES = set(ELEMENTS) | {"Intro D", "Ending D", "Break AA"}
 SETUP = "SInt"
 
 
STYLE_PATCH
patch -p1 <<'STYLE_PATCH'
diff --git a/_bench/engine_parity.py b/_bench/engine_parity.py
--- a/_bench/engine_parity.py
+++ b/_bench/engine_parity.py
@@ -60,11 +60,11 @@ def main():
                 f.unlink(missing_ok=True)
             run = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")
             command, *rest = how
-            subprocess.run([str(engine), command, str(model_path), *rest, BPM, str(cpp), "--setup"], **run)
+            done_cpp = subprocess.run([str(engine), command, str(model_path), *rest, BPM, str(cpp), "--setup"], **run)
             proto_args = rest if command == "play" else rest      # the prototype takes the same arguments
-            subprocess.run([sys.executable, "-B", "-X", "utf8", str(root / "_bench" / "engine_proto.py"), str(root),
-                            str(path), *proto_args, BPM, str(py), "--setup"], **run)
-            if not cpp.exists() or not py.exists():
+            done_py = subprocess.run([sys.executable, "-B", "-X", "utf8", str(root / "_bench" / "engine_proto.py"), str(root),
+                                      str(path), *proto_args, BPM, str(py), "--setup"], **run)
+            if done_cpp.returncode != 0 or done_py.returncode != 0 or not cpp.exists() or not py.exists():
                 results["failed to run"] += 1
                 print(f"RUN FAILED  {path.relative_to(args.corpus)} {label} (cpp {cpp.exists()}, py {py.exists()})")
                 continue
@@ -79,6 +79,9 @@ def main():
                 print(f"DIFFERENT  {path.relative_to(args.corpus)} {label}: {len(a)} vs {len(b)} events;"
                       f" first at {k}: {a[k] if k < len(a) else None} vs {b[k] if k < len(b) else None}")
     print(dict(results))
+    # A gate: any failed run or difference fails the check (code review 2026-12-14).
+    if results["failed to run"] or results["different"] or not results["identical"]:
+        sys.exit(1)
 
 
 if __name__ == "__main__":
STYLE_PATCH
