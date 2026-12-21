"""Check the launcher used for engine processes and custom action scripts."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tapcraft.runtime import run_requested_script, script_command


class TestRuntime(unittest.TestCase):
    def test_script_command_supports_source_and_frozen_launchers(self):
        script = "example script.py"
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(script_command(script, "--log"), [sys.executable, script, "--log"])
        with patch.object(sys, "frozen", True, create=True):
            self.assertEqual(
                script_command(script, "--log"),
                [sys.executable, "--run-python-script", script, "--log"],
            )

    def test_bundled_dispatch_runs_script_with_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "sample script.py"
            output = Path(directory) / "output.txt"
            script.write_text(
                "from pathlib import Path\nimport sys\n"
                "Path(sys.argv[1]).write_text(sys.argv[2], encoding='utf-8')\n",
                encoding="utf-8",
            )
            argv = ["TapCraft.exe", "--run-python-script", str(script), str(output), "passed"]
            with patch.object(sys, "argv", argv), patch.object(sys, "path", sys.path.copy()):
                self.assertTrue(run_requested_script())
            self.assertEqual(output.read_text(encoding="utf-8"), "passed")

    def test_normal_launch_does_not_dispatch_a_script(self):
        with patch.object(sys, "argv", ["TapCraft.exe"]):
            self.assertFalse(run_requested_script())
