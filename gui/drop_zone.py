import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from typing import Callable

import customtkinter as ctk


class DropZone(ctk.CTkFrame):
    """Drag-and-drop area + Browse button for adding files."""

    def __init__(self, master, on_files_added: Callable[[list[Path]], None], **kwargs):
        super().__init__(master, **kwargs)
        self._on_files_added = on_files_added
        self._build()
        self._setup_dnd()

    def _build(self):
        self.configure(
            fg_color=("gray90", "gray17"),
            border_width=2,
            border_color=("gray70", "gray40"),
            corner_radius=10
        )
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.grid(row=0, column=0, padx=20, pady=20)

        ctk.CTkLabel(
            inner,
            text="Drop files here",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=(0, 4))

        ctk.CTkLabel(
            inner,
            text="Video, image, or document files of any type",
            font=ctk.CTkFont(size=12),
            text_color=("gray50", "gray60")
        ).pack(pady=(0, 12))

        ctk.CTkButton(
            inner,
            text="Browse Files",
            width=140,
            command=self._browse
        ).pack()

    def _setup_dnd(self):
        """Attempt to register tkinterdnd2 drop target; fail silently if unavailable."""
        try:
            self.drop_target_register('DND_Files')  # type: ignore[attr-defined]
            self.dnd_bind('<<Drop>>', self._on_drop)  # type: ignore[attr-defined]
        except (AttributeError, tk.TclError):
            pass  # tkinterdnd2 not available; Browse still works

    def _on_drop(self, event):
        raw = event.data
        # Parse space-separated paths; handle {} quoted paths (Tk convention)
        paths = self._parse_drop_data(raw)
        valid = [p for p in paths if p.exists()]
        if valid:
            self._on_files_added(valid)

    def _browse(self):
        result = filedialog.askopenfilenames(
            title="Select files to compress",
            filetypes=[("All files", "*.*")]
        )
        if result:
            self._on_files_added([Path(p) for p in result])

    @staticmethod
    def _parse_drop_data(raw: str) -> list[Path]:
        """Handle both {path with spaces} and plain space-separated paths."""
        paths = []
        raw = raw.strip()
        i = 0
        while i < len(raw):
            if raw[i] == '{':
                end = raw.find('}', i)
                if end == -1:
                    break
                paths.append(Path(raw[i + 1:end]))
                i = end + 2
            else:
                end = raw.find(' ', i)
                if end == -1:
                    paths.append(Path(raw[i:]))
                    break
                paths.append(Path(raw[i:end]))
                i = end + 1
        return paths
