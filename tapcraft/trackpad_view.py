"""Display live Windows touchpad contacts in TapCraft and on the desktop."""

import json
import tkinter as tk
from collections import deque
from pathlib import Path
from time import monotonic
from tkinter import messagebox

from tapcraft.platforms import windows_overlay as desktop
from tapcraft.platforms.trackpad_input import RawTouchpad

BACKGROUND = "#1a1a2e"
SURFACE = "#101a30"
TEXT = "#eaeaea"
SUBTLE = "#aebbd6"
GRID = "#345073"
CONTACT_COLORS = ("#64ffda", "#ff8b9e", "#99baff", "#ffcb76", "#d0a9ff", "#a8ed83")
TRAIL_SECONDS = 1.2
KEY_LINGER_SECONDS = 0.85
MIN_WIDTH, MIN_HEIGHT = 252, 160


class TrackpadOverlay(tk.Toplevel):
    def __init__(self, owner, on_resize, on_hide, on_layout):
        super().__init__(owner, bg=SURFACE)
        self.withdraw()
        self.overrideredirect(True)
        self.title("TapCraft Trackpad Overlay")
        self.geometry("304x200")
        self.window = None
        self.header_window = None
        self.drag = None
        self.save_layout = on_layout

        # A separate window gives the header real hit targets while the display
        # below continues to pass clicks through to windows in other processes.
        self.controls = tk.Toplevel(self, bg=SURFACE)
        self.controls.withdraw()
        self.controls.overrideredirect(True)
        self.controls.title("TapCraft Overlay Controls")
        self.header = tk.Frame(self.controls, bg=SURFACE, cursor="fleur", padx=8, pady=4)
        self.header.pack(fill="both", expand=True)
        self.resize_grip = tk.Label(self.header, text="↖", bg=SURFACE, fg=SUBTLE,
                                    font=("Segoe UI", 12, "bold"), cursor="size_nw_se")
        self.resize_grip.pack(side="left", padx=(0, 6))
        self.caption = tk.Label(self.header, text="Trackpad", font=("Segoe UI", 10, "bold"),
                                bg=SURFACE, fg=TEXT, cursor="fleur")
        self.caption.pack(side="left")
        self.hide_button = tk.Button(
            self.header, text="Hide", command=on_hide, bg=GRID, fg=TEXT,
            activebackground=BACKGROUND, activeforeground=TEXT, relief="flat",
            font=("Segoe UI", 9), padx=8, pady=1, cursor="arrow",
        )
        self.hide_button.pack(side="right")
        self.status = tk.Label(self.header, font=("Segoe UI", 9), bg=SURFACE, fg=SUBTLE, cursor="fleur")
        self.status.pack(side="right", padx=(0, 8))

        self.spacer = tk.Frame(self, bg=SURFACE)
        self.spacer.pack(fill="x")
        self.keys = tk.Label(self, text="Keys idle", font=("Segoe UI", 10, "bold"),
                             bg=GRID, fg=TEXT, height=1, padx=4, pady=2)
        self.keys_shown = False
        self.canvas = tk.Canvas(self, bg=SURFACE, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=2, pady=(0, 2))
        self.canvas.bind("<Configure>", on_resize)
        for widget in (self.header, self.caption, self.status, self.resize_grip):
            widget.bind("<ButtonPress-1>", self._begin_drag)
            widget.bind("<B1-Motion>", self._move_drag)
            widget.bind("<ButtonRelease-1>", self._end_drag)
        self.bind("<Configure>", self._align_header)
        self.protocol("WM_DELETE_WINDOW", on_hide)
        self.controls.protocol("WM_DELETE_WINDOW", on_hide)

    def open(self, owner, layout):
        self.update_idletasks()
        self.header_height = self.header.winfo_reqheight()
        self.spacer.configure(height=self.header_height)
        self.window = desktop.show_overlay(self, owner, layout)
        self.header_window = desktop.get_ancestor(self.controls.winfo_id(), desktop.GA_ROOT)
        desktop.configure_overlay(self.header_window, click_through=False, opacity=248)
        self.controls.deiconify()
        self._align_header()

    def _align_header(self, event=None):
        if self.header_window is not None and (event is None or event.widget is self):
            x, y, width, _ = desktop.bounds(self.window)
            desktop.position(self.header_window, x, y, width, self.header_height)

    def set_keys(self, shown, text=""):
        if shown != self.keys_shown:
            if shown:
                self.keys.pack(side="bottom", fill="x", padx=12, pady=(0, 8), before=self.canvas)
            else:
                self.keys.pack_forget()
            self.keys_shown = shown
        self.keys.configure(text=text or "Keys idle")

    def _begin_drag(self, event):
        self.drag = (event.x_root, event.y_root, desktop.bounds(self.window),
                     event.widget is self.resize_grip)
        return "break"

    def _move_drag(self, event):
        if self.drag is None:
            return
        start_x, start_y, (x, y, width, height), resizing = self.drag
        dx, dy = event.x_root - start_x, event.y_root - start_y
        if resizing:
            new_width, new_height = max(MIN_WIDTH, width - dx), max(MIN_HEIGHT, height - dy)
            x, y = x + width - new_width, y + height - new_height
            width, height = new_width, new_height
        else:
            x, y = x + dx, y + dy
        desktop.place(self.window, x, y, width, height)
        self._align_header()
        return "break"

    def _end_drag(self, _event):
        if self.drag is not None:
            self.drag = None
            self.save_layout()
        return "break"


class LiveTrackpad(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BACKGROUND)
        self.owner = parent.winfo_toplevel()
        self.tab_visible = False
        self.overlay = None
        self.layout_path = Path("overlay-layout.json")
        self.listener = None
        self.tick = None
        self.active = {}
        self.trails = {}
        self.input_error = None
        self.received_frame = False
        self.dirty = True
        self.show_keys = tk.BooleanVar(self, value=False)
        self.keys_enabled = False
        self.keys_down = {}
        self.key_chord = ""
        self.key_linger_until = 0

        header = tk.Frame(self, bg=BACKGROUND)
        header.pack(fill="x", padx=24, pady=(18, 6))
        tk.Label(header, text="Live Trackpad", font=("Segoe UI", 19, "bold"),
                 bg=BACKGROUND, fg=TEXT).pack(side="left")
        self.status = tk.Label(header, text="", font=("Segoe UI", 11), bg=BACKGROUND, fg=SUBTLE)
        self.status.pack(side="right")
        controls = tk.Frame(self, bg=BACKGROUND)
        controls.pack(fill="x", padx=24)
        tk.Label(controls, text="Move one or more fingers across your trackpad to see their paths.",
                 font=("Segoe UI", 10), bg=BACKGROUND, fg=SUBTLE).pack(side="left")
        self.overlay_button = tk.Button(
            controls, text="Show overlay", command=self.toggle_overlay,
            font=("Segoe UI", 10), bg=GRID, fg=TEXT, activebackground=SURFACE,
            activeforeground=TEXT, relief="flat", padx=10, pady=4,
        )
        self.overlay_button.pack(side="right")
        tk.Checkbutton(
            controls, text="Show keys", variable=self.show_keys, command=self._sync_capture,
            selectcolor=SURFACE, bg=BACKGROUND, fg=TEXT, activebackground=BACKGROUND,
            activeforeground=TEXT, font=("Segoe UI", 10),
        ).pack(side="right", padx=(0, 8))

        self.canvas = tk.Canvas(self, bg=BACKGROUND, highlightthickness=0, height=360)
        self.canvas.pack(fill="both", expand=True, padx=24, pady=(8, 16))
        self.canvas.bind("<Configure>", self._resize)
        self.bind("<Map>", self._show_tab)
        self.bind("<Unmap>", self._hide_tab)

    def _show_tab(self, _event):
        self.tab_visible = True
        self._sync_capture()

    def _hide_tab(self, _event):
        self.tab_visible = False
        self._sync_capture()

    def toggle_overlay(self):
        if self.overlay is not None:
            self.hide_overlay()
            return
        overlay = TrackpadOverlay(self.owner, self._resize, self.hide_overlay, self._save_layout)
        try:
            overlay.open(self.owner, self._read_layout())
        except OSError as error:
            overlay.destroy()
            messagebox.showerror("TapCraft overlay", str(error), parent=self.owner)
            return
        self.overlay = overlay
        self.overlay_button.configure(text="Hide overlay")
        self._sync_capture()

    def hide_overlay(self):
        self._destroy_overlay()
        self.overlay_button.configure(text="Show overlay")
        self._sync_capture()

    def _read_layout(self):
        try:
            layout = json.loads(self.layout_path.read_text(encoding="utf-8"))
            if (isinstance(layout, list) and len(layout) == 4
                    and all(type(value) is int and abs(value) < 100_000 for value in layout)
                    and layout[2] >= MIN_WIDTH and layout[3] >= MIN_HEIGHT):
                return layout
        except (OSError, ValueError):
            pass
        return None

    def _save_layout(self):
        try:
            layout = desktop.bounds(self.overlay.window)
            self.layout_path.write_text(json.dumps(layout), encoding="utf-8")
        except OSError:
            pass

    def _sync_capture(self):
        self.dirty = True
        if not self.tab_visible and self.overlay is None:
            self._stop_capture()
            return
        if self.listener is None:
            self.input_error = None
            self.received_frame = False
            try:
                self.listener = RawTouchpad(self.owner.winfo_id(), self._receive, self._error)
            except OSError as error:
                self._error(str(error))
        self._sync_keyboard()
        if self.tick is None:
            self._update()

    def _sync_keyboard(self):
        enabled = self.overlay is not None and self.show_keys.get()
        if self.listener is not None:
            try:
                self.listener.set_keyboard_callback(self._receive_key if enabled else None)
            except OSError as error:
                self.show_keys.set(False)
                enabled = False
                messagebox.showerror("TapCraft keyboard overlay", str(error), parent=self.owner)
        self.keys_enabled = enabled
        if not enabled:
            self.keys_down.clear()
            self.key_chord = ""
            self.key_linger_until = 0

    def _pressed_keys(self):
        return " + ".join(dict.fromkeys(self.keys_down.values()))

    def _receive_key(self, device, key, label, pressed):
        # The raw-input window procedure runs inside Tk's Windows message loop.
        if not self.keys_enabled:
            return
        if key is None:
            self.keys_down = {identifier: name for identifier, name in self.keys_down.items()
                              if identifier[0] != device}
            self.key_chord = self._pressed_keys()
            self.key_linger_until = 0
        elif pressed and label:
            self.keys_down[device, key] = label
            self.key_chord = self._pressed_keys()
            self.key_linger_until = 0
        elif not pressed and self.keys_down.pop((device, key), None) is not None:
            self.key_linger_until = monotonic() + KEY_LINGER_SECONDS
        self.dirty = True

    def _destroy_overlay(self):
        if self.overlay is not None:
            overlay = self.overlay
            self.overlay = None
            overlay.destroy()

    def stop(self):
        self._destroy_overlay()
        self._stop_capture()

    def _stop_capture(self):
        if self.tick is not None:
            self.after_cancel(self.tick)
            self.tick = None
        if self.listener is not None:
            self.listener.close()
            self.listener = None
        self.active.clear()
        self.trails.clear()
        self.keys_enabled = False
        self.keys_down.clear()
        self.key_chord = ""
        self.key_linger_until = 0

    def _error(self, message):
        self.input_error = message
        self.dirty = True

    def _receive(self, device, contacts):
        now = monotonic()
        previous = self.active.get(device, {})
        for contact, point in contacts.items():
            key = (device, contact)
            if contact not in previous or key not in self.trails:
                self.trails[key] = deque(maxlen=256)
            trail = self.trails[key]
            if not trail or trail[-1][1:] != point:
                trail.append((now, *point))
        if contacts:
            self.active[device] = contacts
        else:
            self.active.pop(device, None)
        self.received_frame = True
        self.dirty = True

    def _resize(self, _event):
        self.dirty = True
        if self.listener is None:
            self._draw()

    def _update(self):
        self.tick = None
        now = monotonic()
        if self.key_linger_until and now >= self.key_linger_until:
            self.key_chord = self._pressed_keys()
            self.key_linger_until = 0
            self.dirty = True
        cutoff = now - TRAIL_SECONDS
        for key, points in list(self.trails.items()):
            while points and points[0][0] < cutoff:
                points.popleft()
                self.dirty = True
            if not points:
                self.trails.pop(key)
        if self.dirty:
            self._draw()
            self.dirty = False
        if self.listener is not None:
            self.tick = self.after(24, self._update)

    def _draw(self):
        count = sum(len(contacts) for contacts in self.active.values())
        if self.input_error and not self.received_frame:
            status = f"Touchpad input unavailable · {self.input_error}"
        elif not self.received_frame:
            status = "Waiting for touchpad input"
        else:
            status = f"{count} {'contact' if count == 1 else 'contacts'}"
        if self.tab_visible:
            self.status.configure(text=status)
            self._draw_pad(self.canvas)
        if self.overlay is not None:
            overlay_status = status
            if not self.received_frame:
                overlay_status = "Input unavailable" if self.input_error else "Waiting for touch"
            self.overlay.status.configure(text=overlay_status)
            self.overlay.set_keys(self.show_keys.get(), self.key_chord)
            self._draw_pad(self.overlay.canvas, compact=True)

    def _draw_pad(self, canvas, compact=False):
        canvas.delete("all")
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width <= 24 or height <= 24:
            return
        pad_width = min(width - 24, (height - 24) * 1.7)
        pad_height = pad_width / 1.7
        left, top = (width - pad_width) / 2, (height - pad_height) / 2
        right, bottom = left + pad_width, top + pad_height
        canvas.create_rectangle(left, top, right, bottom, fill=SURFACE, outline=GRID, width=2)
        for fraction in (1 / 3, 2 / 3):
            x = left + pad_width * fraction
            y = top + pad_height * fraction
            canvas.create_line(x, top, x, bottom, fill=GRID, dash=(3, 6))
            canvas.create_line(left, y, right, y, fill=GRID, dash=(3, 6))

        for (_, contact), trail in self.trails.items():
            color = CONTACT_COLORS[contact % len(CONTACT_COLORS)]
            points = [(left + x * pad_width, top + y * pad_height) for _, x, y in trail]
            if len(points) > 1:
                canvas.create_line(points, fill=color, width=2, capstyle=tk.ROUND, joinstyle=tk.ROUND)
            if points:
                x, y = points[-1]
                canvas.create_oval(x - 4, y - 4, x + 4, y + 4, outline=color, width=1)
        radius = 6 if compact else 9
        for contacts in self.active.values():
            for contact, (x, y) in contacts.items():
                px, py = left + x * pad_width, top + y * pad_height
                color = CONTACT_COLORS[contact % len(CONTACT_COLORS)]
                canvas.create_oval(px - radius, py - radius, px + radius, py + radius,
                                   fill=color, outline=TEXT, width=2)
