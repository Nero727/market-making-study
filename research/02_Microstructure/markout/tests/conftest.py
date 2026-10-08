"""pytest setup for the task-7 tests: put the four code folders on sys.path (folder layout 2026-10-06)."""
import importlib
import os
import sys

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code")
for _sub in ("shared", "quality_check", "measurement", "presentation"):
    sys.path.insert(0, os.path.join(_CODE, _sub))

# In a root pytest run, research/01_Foundation/tests/test_regressions.py registers one of its scripts in
# sys.modules under the name "struct", shadowing the standard library for the rest of the session; the
# keccak backend used by the side-chain check needs struct.calcsize.  Restore the standard module (that
# test keeps its own reference, so it is unaffected).
if not hasattr(sys.modules.get("struct"), "calcsize"):
    sys.modules.pop("struct", None)
    importlib.import_module("struct")
