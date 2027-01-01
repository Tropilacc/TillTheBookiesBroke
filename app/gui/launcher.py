"""Small manual Windows launcher. Discord is the main tracker interface."""

from pathlib import Path
import os
import tkinter as tk
from tkinter import messagebox, ttk

from controller_process import ControllerProcess


PROJECT = Path(__file__).resolve().parents[2]


class Launcher:
    def __init__(self, window):
        self.window = window
        self.controller = ControllerProcess(PROJECT)
        self.closing = False

        window.title("Till the Bookies Broke")
        window.geometry("520x320")
        window.minsize(460, 290)
        window.protocol("WM_DELETE_WINDOW", self.close_window)

        content = ttk.Frame(window, padding=20)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Till the Bookies Broke",
                  font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(content, text="Discord Controller - Setup",
                  font=("Segoe UI", 11)).pack(anchor="w", pady=(2, 18))
        self.status = tk.StringVar(value=self.controller.status)
        ttk.Label(content, textvariable=self.status, wraplength=460).pack(anchor="w")
        ttk.Label(content, text="No live racing alerts are enabled.").pack(anchor="w")

        buttons = ttk.Frame(content)
        buttons.pack(anchor="w", pady=18)
        self.start_button = ttk.Button(buttons, text="Start Discord", command=self.start)
        self.start_button.pack(side="left", padx=(0, 8))
        self.stop_button = ttk.Button(buttons, text="Stop Discord", command=self.stop)
        self.stop_button.pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Open Logs", command=self.open_logs).pack(side="left")

        self.log_path = tk.StringVar(value="No session log yet.")
        ttk.Label(content, textvariable=self.log_path, wraplength=460).pack(anchor="w")
        self.refresh()

    def start(self):
        try:
            self.controller.start()
            if self.controller.log_file:
                self.log_path.set(f"Log: {self.controller.log_file.name}")
        except OSError as error:
            messagebox.showerror("Could not start controller", str(error))

    def stop(self):
        try:
            self.controller.stop()
        except OSError as error:
            messagebox.showerror("Could not request stop", str(error))

    def open_logs(self):
        logs = PROJECT / "logs"
        logs.mkdir(exist_ok=True)
        os.startfile(logs)

    def refresh(self):
        self.controller.tick()
        self.status.set(self.controller.status)
        self.start_button.configure(
            state="disabled" if self.controller.running or self.closing else "normal"
        )
        self.stop_button.configure(
            state="normal" if self.controller.running and self.controller.stop_deadline is None else "disabled"
        )
        if self.closing and not self.controller.running:
            self.window.destroy()
            return
        self.window.after(250, self.refresh)

    def close_window(self):
        if self.controller.running:
            if not messagebox.askyesno(
                "Stop Discord controller?",
                "Closing will stop the Discord controller. Minimize instead to leave it running.",
            ):
                return
            self.closing = True
            self.stop()
        else:
            self.window.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Launcher(window)
    window.mainloop()
