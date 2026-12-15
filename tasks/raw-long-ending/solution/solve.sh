#!/bin/bash
# The owner's fix: the Python part of commit d94ff3a that belongs to this task.
cd /app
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
