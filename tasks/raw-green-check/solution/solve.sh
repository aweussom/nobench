#!/bin/bash
# The owner's fix: the Python part of commit d94ff3a that belongs to this task.
cd /app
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
