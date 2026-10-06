"""pytest setup for the task-7 tests: put the four code folders on sys.path (folder layout 2026-10-06)."""
import os
import sys

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code")
for _sub in ("shared", "quality_check", "measurement", "presentation"):
    sys.path.insert(0, os.path.join(_CODE, _sub))
