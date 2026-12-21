"""Launch TapCraft's Python entry points in source and bundled builds."""

import runpy
import sys
from pathlib import Path


def script_command(path, *args):
    """Return the command line for running a Python script."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--run-python-script", str(path), *args]
    return [sys.executable, str(path), *args]


def run_requested_script():
    """Dispatch the child-process entry point of a bundled executable."""
    if len(sys.argv) < 3 or sys.argv[1] != "--run-python-script":
        return False
    path = Path(sys.argv[2]).resolve()
    sys.argv = [str(path), *sys.argv[3:]]
    sys.path.insert(0, str(path.parent))
    runpy.run_path(str(path), run_name="__main__")
    return True
