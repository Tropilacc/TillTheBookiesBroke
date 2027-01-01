"""Test local process control without Discord, credentials, or network access."""

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "gui"))
from controller_process import ControllerProcess


class ControllerTests(unittest.TestCase):
    def test_forced_stop_if_unresponsive(self):
        with tempfile.TemporaryDirectory() as directory:
            controller = ControllerProcess(
                Path(directory), command=[sys.executable, "-c", "import time; time.sleep(60)"],
                stop_timeout=0.05,
            )
            try:
                controller.start()
                controller.stop()
                time.sleep(0.06)
                controller.tick()
                controller.process.wait(timeout=5)
                controller.tick()
                self.assertTrue(controller.forced)
                self.assertFalse(controller.stop_file.exists())
            finally:
                if controller.running:
                    controller.process.kill()
                    controller.process.wait()

    def test_start_stop_and_log(self):
        with tempfile.TemporaryDirectory() as directory:
            command = [
                sys.executable, "-u", "-c",
                "import os, time; from pathlib import Path;"
                "p=Path(os.environ['TTBB_CONTROLLER_STOP_FILE']);"
                "print('fake controller ready');"
                "\nwhile not p.exists(): time.sleep(0.01)",
            ]
            controller = ControllerProcess(Path(directory), command=command)
            try:
                controller.start()
                self.assertTrue(controller.running)
                original_pid = controller.process.pid
                controller.start()
                self.assertEqual(controller.process.pid, original_pid)
                controller.stop()
                deadline = time.monotonic() + 5
                while controller.running and time.monotonic() < deadline:
                    controller.tick()
                    time.sleep(0.01)
                self.assertFalse(controller.running)
                controller.tick()
                self.assertFalse(controller.stop_file.exists())
                self.assertEqual(controller.process.returncode, 0)
                self.assertIn("fake controller ready", controller.log_file.read_text())
            finally:
                if controller.running:
                    controller.process.kill()
                    controller.process.wait()


if __name__ == "__main__":
    unittest.main()
