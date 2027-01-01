"""Verify an existing controller lock rejects a second process and is released."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parents[1] / "app" / "discord_bot"
sys.path.insert(0, str(MODULE_DIR))
from controller_lock import controller_lock


class ControllerLockTests(unittest.TestCase):
    def test_lock_rejects_second_process_and_releases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.lock"
            command = [
                sys.executable, "-c",
                "import sys; from pathlib import Path; "
                "sys.path.insert(0, sys.argv[1]); "
                "from controller_lock import controller_lock; "
                "\nwith controller_lock(Path(sys.argv[2])): pass",
                str(MODULE_DIR), str(path),
            ]
            with controller_lock(path):
                result = subprocess.run(command, capture_output=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Another controller", result.stderr)
            result = subprocess.run(command, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
