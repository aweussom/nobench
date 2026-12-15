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
