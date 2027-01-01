"""Start and stop a single controller process without arbitrary shell commands."""

from datetime import datetime
from pathlib import Path
import os
import subprocess
import time
import uuid


class ControllerProcess:
    def __init__(self, project: Path, command=None, stop_timeout=10.0):
        self.project = project
        self.command = command or [
            str(project / ".venv" / "Scripts" / "python.exe"),
            "-u",
            str(project / "app" / "discord_bot" / "control_bot.py"),
        ]
        self.stop_timeout = stop_timeout
        self.process = None
        self.stop_file = None
        self.log_file = None
        self.stop_deadline = None
        self.forced = False

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self):
        if self.running:
            return
        data = self.project / "data"
        logs = self.project / "logs"
        data.mkdir(parents=True, exist_ok=True)
        logs.mkdir(parents=True, exist_ok=True)
        session = uuid.uuid4().hex
        self.stop_file = data / f"discord_stop_{session}.signal"
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        self.log_file = logs / f"discord-controller_{stamp}_{session[:8]}.log"
        env = os.environ.copy()
        env["TTBB_CONTROLLER_STOP_FILE"] = str(self.stop_file)
        self.stop_deadline = None
        self.forced = False
        with self.log_file.open("ab") as output:
            self.process = subprocess.Popen(
                self.command,
                cwd=self.project,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )

    def stop(self):
        if self.running and self.stop_deadline is None:
            self.stop_file.touch()
            self.stop_deadline = time.monotonic() + self.stop_timeout

    def tick(self):
        """Call regularly from the GUI without freezing the window."""
        if self.running:
            if self.stop_deadline is not None and time.monotonic() >= self.stop_deadline:
                self.forced = True
                self.process.kill()
            return
        if self.stop_file is not None:
            self.stop_file.unlink(missing_ok=True)
        self.stop_deadline = None

    @property
    def status(self):
        if self.running:
            if self.stop_deadline is not None:
                return "Stopping controller..."
            return "Controller running - check Discord for connection"
        if self.process is None:
            return "Controller stopped"
        if self.forced:
            return "Controller stopped (forced)"
        code = self.process.poll()
        return "Controller stopped" if code == 0 else f"Controller exited (code {code})"
