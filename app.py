import sys
import os

import customtkinter as ctk

from gui.main_window import MainWindow

# Appearance
ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")


def _resource(rel: str) -> str:
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def _make_app_class():
    """Return an App class with optional tkinterdnd2 drag-and-drop support.

    tkinterdnd2 requires its Tk subclass to be the *first* base that calls
    Tk.__init__. We achieve this by building the class dynamically so that
    TkinterDnD.Tk sits before CTk in the MRO only when the library is available.
    """
    try:
        from tkinterdnd2 import TkinterDnD  # type: ignore

        class App(ctk.CTk, TkinterDnD.DnDWrapper):  # type: ignore[misc]
            def __init__(self):
                super().__init__()
                self.TkdndVersion = TkinterDnD._require(self)  # type: ignore[attr-defined]

        return App
    except Exception:
        # tkinterdnd2 unavailable or failed — Browse button still works
        class App(ctk.CTk):  # type: ignore[no-redef]
            def __init__(self):
                super().__init__()

        return App


_AppBase = _make_app_class()


class App(_AppBase):  # type: ignore[valid-type,misc]
    def __init__(self):
        super().__init__()

        self.title("FileZipper")
        self.geometry("820x640")
        self.minsize(680, 520)

        # Set taskbar/window icon
        icon_path = _resource("assets/icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # Clean close — no tray, no minimize-to-system-tray
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        main = MainWindow(self)
        main.pack(fill="both", expand=True)
