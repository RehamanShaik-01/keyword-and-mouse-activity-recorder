"""
Keyboard & Mouse Activity Recorder (visible, local-only prototype)

Features:
- Explicit Start / Stop controls and a visible recording indicator
- Records key presses, mouse clicks, scrolls, timestamps, and screen coordinates
- Saves events locally to CSV
- Clicking an event shows its details
- No network access, stealth mode, or automatic startup

Use only on your own device or with the informed consent of everyone affected.
Note: Global keyboard capture can record sensitive information. Stop recording before
entering passwords, payment details, or private messages.
"""

import csv
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime

try:
    from pynput import keyboard, mouse
except ImportError:
    keyboard = None
    mouse = None


class ActivityRecorder:
    def __init__(self, root):
        self.root = root
        self.root.title("Keyboard & Mouse Activity Recorder")
        self.root.geometry("1000x650")
        self.root.minsize(800, 500)

        self.events = []
        self.recording = False
        self.started_at = None
        self.keyboard_listener = None
        self.mouse_listener = None
        self.event_queue = []

        self._build_ui()
        self.root.after(100, self._drain_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        if keyboard is None or mouse is None:
            self.status_var.set("Missing dependency: install pynput (see instructions below)")
            self.start_button.configure(state="disabled")
            messagebox.showwarning(
                "Dependency required",
                "Install the required package by running:\n\npython -m pip install pynput"
            )

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill="x")

        ttk.Label(
            top, text="Keyboard & Mouse Activity Recorder",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")

        ttk.Label(
            top,
            text="Records activity while running. Use only with permission; avoid recording passwords or private data.",
            wraplength=900
        ).pack(anchor="w", pady=(4, 10))

        controls = ttk.Frame(top)
        controls.pack(fill="x")

        self.start_button = ttk.Button(controls, text="● Start Recording", command=self.start)
        self.start_button.pack(side="left")

        self.stop_button = ttk.Button(
            controls, text="■ Stop Recording", command=self.stop, state="disabled"
        )
        self.stop_button.pack(side="left", padx=8)

        ttk.Button(controls, text="Export CSV…", command=self.export_csv).pack(side="left")
        ttk.Button(controls, text="Clear Events", command=self.clear_events).pack(side="left", padx=8)

        self.status_var = tk.StringVar(value="● Not recording")
        self.status_label = ttk.Label(
            top, textvariable=self.status_var, foreground="#555555",
            font=("Segoe UI", 10, "bold")
        )
        self.status_label.pack(anchor="w", pady=(10, 0))

        table_frame = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        table_frame.pack(fill="both", expand=True)

        columns = ("number", "time", "elapsed", "type", "action", "x", "y")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")
        headings = {
            "number": "#", "time": "Timestamp", "elapsed": "Elapsed (s)",
            "type": "Event", "action": "Key / Action", "x": "Screen X", "y": "Screen Y"
        }
        widths = {"number": 55, "time": 180, "elapsed": 95, "type": 100, "action": 250, "x": 85, "y": 85}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="w")
        self.tree.column("number", anchor="center")
        self.tree.column("x", anchor="center")
        self.tree.column("y", anchor="center")

        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_selected_event)

        detail_frame = ttk.LabelFrame(self.root, text="Selected event details", padding=10)
        detail_frame.pack(fill="x", padx=12, pady=(0, 12))
        self.details_var = tk.StringVar(value="Select an event in the table to inspect its details.")
        ttk.Label(detail_frame, textvariable=self.details_var, wraplength=950).pack(anchor="w")

    def start(self):
        if self.recording:
            return
        if not messagebox.askyesno(
            "Start recording?",
            "Recording may capture typed text from other applications.\n"
            "Do not enter passwords or private information while recording.\n\nStart now?"
        ):
            return

        self.recording = True
        self.started_at = time.monotonic()
        self.status_var.set("● RECORDING — click Stop Recording to end the session")
        self.status_label.configure(foreground="#b00020")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

        self.keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press
        )
        self.mouse_listener = mouse.Listener(
            on_click=self._on_click,
            on_scroll=self._on_scroll
        )
        self.keyboard_listener.start()
        self.mouse_listener.start()

    def stop(self):
        if not self.recording:
            return
        self.recording = False
        for listener in (self.keyboard_listener, self.mouse_listener):
            if listener is not None:
                listener.stop()
        self.keyboard_listener = None
        self.mouse_listener = None
        self.status_var.set(f"● Not recording — {len(self.events)} event(s) captured")
        self.status_label.configure(foreground="#555555")
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")

    def _enqueue(self, event_type, action, x=None, y=None):
        if not self.recording:
            return
        now = datetime.now().astimezone().isoformat(timespec="milliseconds")
        elapsed = round(time.monotonic() - self.started_at, 3)
        self.event_queue.append({
            "timestamp": now,
            "elapsed_seconds": elapsed,
            "event_type": event_type,
            "action": str(action),
            "x": x,
            "y": y
        })

    def _on_key_press(self, key):
        try:
            action = key.char if getattr(key, "char", None) is not None else str(key)
        except Exception:
            action = "key"
        try:
            pos = mouse.Controller().position
            x, y = int(pos[0]), int(pos[1])
        except Exception:
            x, y = None, None
        self._enqueue("KEY_PRESS", action, x, y)

    def _on_click(self, x, y, button, pressed):
        if pressed:
            self._enqueue("MOUSE_CLICK", f"{button} pressed", int(x), int(y))

    def _on_scroll(self, x, y, dx, dy):
        self._enqueue("MOUSE_SCROLL", f"scroll dx={dx}, dy={dy}", int(x), int(y))

    def _drain_queue(self):
        while self.event_queue:
            event = self.event_queue.pop(0)
            self.events.append(event)
            i = len(self.events)
            self.tree.insert(
                "", "end", iid=str(i - 1),
                values=(
                    i, event["timestamp"], event["elapsed_seconds"],
                    event["event_type"], event["action"],
                    event["x"] if event["x"] is not None else "",
                    event["y"] if event["y"] is not None else ""
                )
            )
            self.tree.yview_moveto(1)
        self.root.after(100, self._drain_queue)

    def show_selected_event(self, _event=None):
        selected = self.tree.selection()
        if not selected:
            return
        event = self.events[int(selected[0])]
        self.details_var.set(
            f"Timestamp: {event['timestamp']}  |  Elapsed: {event['elapsed_seconds']} s  |  "
            f"Event: {event['event_type']}  |  Action: {event['action']}  |  "
            f"Screen position: X={event['x']}, Y={event['y']}"
        )

    def export_csv(self):
        if not self.events:
            messagebox.showinfo("Nothing to export", "No events have been recorded yet.")
            return
        path = filedialog.asksaveasfilename(
            title="Export recorded events",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")]
        )
        if not path:
            return
        fields = ["timestamp", "elapsed_seconds", "event_type", "action", "x", "y"]
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(self.events)
            messagebox.showinfo("Export complete", f"Saved {len(self.events)} events to:\n{path}")
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))

    def clear_events(self):
        if self.recording:
            messagebox.showwarning("Stop first", "Stop recording before clearing the event list.")
            return
        if not self.events:
            return
        if messagebox.askyesno("Clear events?", "This removes the current session from memory."):
            self.events.clear()
            for item in self.tree.get_children():
                self.tree.delete(item)
            self.details_var.set("Select an event in the table to inspect its details.")
            self.status_var.set("● Not recording — events cleared")

    def close(self):
        if self.recording:
            self.stop()
        self.root.destroy()


if __name__ == "__main__":
    app_root = tk.Tk()
    app = ActivityRecorder(app_root)
    app_root.mainloop()
