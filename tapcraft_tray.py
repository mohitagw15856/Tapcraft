"""Windows notification-area launcher for TapCraft."""

import ctypes as ct
import json
import os
import shutil
import sys
import tkinter as tk
from ctypes import wintypes as wt
from pathlib import Path
from queue import Empty, SimpleQueue

import pystray
from PIL import Image, ImageDraw

from tapcraft.platforms.trackpad_input import _api
from tapcraft.runtime import run_requested_script
from tapcraft_gui import TapCraftGUI

RESOURCES = Path(__file__).resolve().parent
INSTANCE_NAME = r"Local\TapCraft.Tray.Instance"
SHOW_EVENT_NAME = r"Local\TapCraft.Tray.ShowOverlay"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0

kernel32 = ct.WinDLL("kernel32", use_last_error=True)
create_event = _api(kernel32, "CreateEventW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
create_mutex = _api(kernel32, "CreateMutexW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.LPCWSTR)
set_event = _api(kernel32, "SetEvent", wt.BOOL, wt.HANDLE)
wait_event = _api(kernel32, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
close_handle = _api(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)


def tray_image():
    image = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((6, 6, 122, 122), radius=28, fill="#16213e")
    draw.rounded_rectangle((22, 34, 106, 94), radius=13, outline="#86e9de", width=8)
    draw.ellipse((43, 50, 61, 68), fill="#64ffda")
    draw.ellipse((67, 62, 85, 80), fill="#ff8b9e")
    return image


def prepare_data():
    if not getattr(sys, "frozen", False):
        os.chdir(RESOURCES)
        return
    data = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "TapCraft"
    data.mkdir(parents=True, exist_ok=True)
    config = data / "config.yaml"
    if not config.exists():
        shutil.copyfile(RESOURCES / config.name, config)
    os.chdir(data)


class TrayApp:
    def __init__(self, root, show_event):
        self.root = root
        self.show_event = show_event
        self.commands = SimpleQueue()
        self.pending = None
        self.preferences = Path("tray-preferences.json")
        self.root.withdraw()
        icon_path = RESOURCES / "TapCraft.ico"
        if icon_path.is_file():
            self.root.iconbitmap(default=str(icon_path))
        self.gui = TapCraftGUI(root)
        self.view = self.gui.live_trackpad
        self.gui.notebook.select(self.view)
        self.view.show_keys.set(self._read_show_keys())
        self.view.show_keys.trace_add("write", self._save_show_keys)
        self.root.protocol("WM_DELETE_WINDOW", self.root.withdraw)

        menu = pystray.Menu(
            pystray.MenuItem("Settings", lambda *_: self.commands.put(self.open_settings), default=True),
            pystray.MenuItem("Show / hide overlay", lambda *_: self.commands.put(self.view.toggle_overlay)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", lambda *_: self.commands.put(self.exit)),
        )
        self.icon = pystray.Icon("TapCraft", tray_image(), "TapCraft", menu)

    def _read_show_keys(self):
        try:
            settings = json.loads(self.preferences.read_text(encoding="utf-8"))
            if isinstance(settings, dict) and isinstance(settings.get("show_keys"), bool):
                return settings["show_keys"]
        except (OSError, ValueError):
            pass
        return False

    def _save_show_keys(self, *_):
        try:
            data = {"show_keys": self.view.show_keys.get()}
            self.preferences.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def open_settings(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def show_overlay(self):
        if self.view.overlay is None:
            self.view.toggle_overlay()

    def poll(self):
        if self.show_event and wait_event(self.show_event, 0) == WAIT_OBJECT_0:
            self.show_overlay()
        while True:
            try:
                command = self.commands.get_nowait()
            except Empty:
                break
            if command == self.exit:
                self.exit()
                return
            command()
        self.pending = self.root.after(75, self.poll)

    def exit(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        self.icon.stop()
        self.gui.on_close()

    def start(self):
        self.icon.run_detached()
        self.root.after_idle(self.show_overlay)
        self.pending = self.root.after(75, self.poll)


def main():
    if run_requested_script():
        return

    show_event = create_event(None, False, False, SHOW_EVENT_NAME)
    if not show_event:
        raise ct.WinError(ct.get_last_error())
    mutex = create_mutex(None, False, INSTANCE_NAME)
    lock_error = ct.get_last_error()
    try:
        if not mutex:
            raise ct.WinError(lock_error)
        if lock_error == ERROR_ALREADY_EXISTS:
            set_event(show_event)
            return
        prepare_data()
        root = tk.Tk()
        app = TrayApp(root, show_event)
        app.start()
        root.mainloop()
    finally:
        if mutex:
            close_handle(mutex)
        close_handle(show_event)


if __name__ == "__main__":
    main()
