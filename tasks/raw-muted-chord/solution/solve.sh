#!/bin/bash
# The owner's fix: the Python part of commit d94ff3a that belongs to this task.
cd /app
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
