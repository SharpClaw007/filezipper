import os
import threading
from pathlib import Path

import customtkinter as ctk

from compression.dispatcher import get_compressor
from gui.drop_zone import DropZone
from gui.file_row import FileRow
from utils.file_utils import format_size


class MainWindow(ctk.CTkFrame):
    """Primary application frame: drop zone, file list, controls."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._rows: list[FileRow] = []
        self._compressing = False
        self._build()

    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Drop zone ────────────────────────────────────────────────────────
        self._drop_zone = DropZone(
            self,
            on_files_added=self._add_files,
            height=120
        )
        self._drop_zone.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")

        # ── File list (scrollable) ────────────────────────────────────────────
        self._scroll_frame = ctk.CTkScrollableFrame(
            self,
            label_text="",
            fg_color=("gray95", "gray13"),
            corner_radius=8
        )
        self._scroll_frame.grid(row=1, column=0, padx=16, pady=4, sticky="nsew")
        self._scroll_frame.grid_columnconfigure(0, weight=1)

        self._empty_label = ctk.CTkLabel(
            self._scroll_frame,
            text="Add files to get started",
            font=ctk.CTkFont(size=13),
            text_color=("gray60", "gray50")
        )
        self._empty_label.grid(row=0, column=0, pady=40)

        # ── Bottom controls ───────────────────────────────────────────────────
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=0, padx=16, pady=(6, 4), sticky="ew")
        bottom.grid_columnconfigure(1, weight=1)

        # Global target
        ctk.CTkLabel(bottom, text="Set all targets to:").grid(
            row=0, column=0, padx=(0, 6), pady=4
        )
        self._global_target = ctk.CTkEntry(
            bottom, width=70, placeholder_text="MB", justify="center"
        )
        self._global_target.grid(row=0, column=1, padx=2, pady=4, sticky="w")
        ctk.CTkLabel(bottom, text="MB").grid(row=0, column=2, padx=(2, 8), pady=4)
        ctk.CTkButton(
            bottom, text="Apply to all", width=110, height=30,
            command=self._apply_global_target
        ).grid(row=0, column=3, padx=4, pady=4)

        # Clear all
        ctk.CTkButton(
            bottom, text="Clear All", width=90, height=30,
            fg_color="transparent",
            border_width=1,
            text_color=("gray40", "gray70"),
            hover_color=("gray80", "gray25"),
            command=self._clear_all
        ).grid(row=0, column=4, padx=4, pady=4)

        # ── Action bar ───────────────────────────────────────────────────────
        action = ctk.CTkFrame(self, fg_color="transparent")
        action.grid(row=3, column=0, padx=16, pady=(2, 4), sticky="ew")
        action.grid_columnconfigure(0, weight=1)

        self._compress_btn = ctk.CTkButton(
            action,
            text="Compress All",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_compression
        )
        self._compress_btn.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="ew")

        ctk.CTkButton(
            action,
            text="Open Output Folder",
            width=160, height=42,
            fg_color=("gray80", "gray25"),
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            command=self._open_output_folder
        ).grid(row=0, column=1, pady=4)

        # ── Overall progress ─────────────────────────────────────────────────
        overall = ctk.CTkFrame(self, fg_color="transparent")
        overall.grid(row=4, column=0, padx=16, pady=(0, 14), sticky="ew")
        overall.grid_columnconfigure(0, weight=1)

        self._overall_bar = ctk.CTkProgressBar(overall, height=10)
        self._overall_bar.set(0)
        self._overall_bar.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self._overall_label = ctk.CTkLabel(
            overall, text="", font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60"), width=120, anchor="e"
        )
        self._overall_label.grid(row=0, column=1)

    # ──────────────────────────────────────────────────────────────────────────
    # File management
    # ──────────────────────────────────────────────────────────────────────────

    def _add_files(self, paths: list[Path]) -> None:
        existing = {r.file_path for r in self._rows}
        new_paths = [p for p in paths if p not in existing]
        for path in new_paths:
            self._add_row(path)
        self._update_empty_label()

    def _add_row(self, path: Path) -> None:
        row = FileRow(
            self._scroll_frame,
            file_path=path,
            remove_cb=self._remove_row
        )
        row.grid(row=len(self._rows), column=0, padx=4, pady=3, sticky="ew")
        self._rows.append(row)

    def _remove_row(self, row: FileRow) -> None:
        row.grid_forget()
        row.destroy()
        self._rows.remove(row)
        # Re-grid remaining rows
        for i, r in enumerate(self._rows):
            r.grid(row=i, column=0, padx=4, pady=3, sticky="ew")
        self._update_empty_label()

    def _clear_all(self) -> None:
        for row in list(self._rows):
            row.grid_forget()
            row.destroy()
        self._rows.clear()
        self._update_empty_label()
        self._overall_bar.set(0)
        self._overall_label.configure(text="")

    def _update_empty_label(self) -> None:
        if self._rows:
            self._empty_label.grid_forget()
        else:
            self._empty_label.grid(row=0, column=0, pady=40)

    def _apply_global_target(self) -> None:
        val = self._global_target.get().strip()
        if not val:
            return
        try:
            mb = float(val)
            if mb > 0:
                for row in self._rows:
                    row.set_target_mb(mb)
        except ValueError:
            pass

    # ──────────────────────────────────────────────────────────────────────────
    # Compression
    # ──────────────────────────────────────────────────────────────────────────

    def _start_compression(self) -> None:
        if self._compressing or not self._rows:
            return

        # Validate all rows have a target
        jobs = []
        for row in self._rows:
            tb = row.get_target_bytes()
            if tb is None:
                self._show_error("Please set a target size (MB) for all files.")
                return
            jobs.append((row, tb))

        self._compressing = True
        self._compress_btn.configure(text="Compressing...", state="disabled")
        for row in self._rows:
            row.reset()

        self._overall_bar.set(0)
        self._overall_label.configure(text=f"0 / {len(jobs)} files")
        self._last_output_dir: Path | None = None

        def run():
            completed = 0
            for row, target_bytes in jobs:
                job = get_compressor(row.file_path, target_bytes)

                def make_progress_cb(r):
                    def cb(f):
                        try:
                            self.after(0, r.set_progress, f)
                        except Exception:
                            pass  # widget may have been destroyed
                    return cb

                result = job.compress(make_progress_cb(row))
                try:
                    self.after(0, row.set_result, result)
                except Exception:
                    pass  # widget may have been destroyed mid-compression
                completed += 1

                if result.output_path:
                    self._last_output_dir = result.output_path.parent

                self.after(0, self._update_overall, completed, len(jobs))

            self.after(0, self._on_compression_done)

        threading.Thread(target=run, daemon=True).start()

    def _update_overall(self, completed: int, total: int) -> None:
        self._overall_bar.set(completed / total)
        self._overall_label.configure(text=f"{completed} / {total} files")

    def _on_compression_done(self) -> None:
        self._compressing = False
        self._compress_btn.configure(text="Compress All", state="normal")

    def _open_output_folder(self) -> None:
        folder = None
        if hasattr(self, '_last_output_dir') and self._last_output_dir:
            folder = self._last_output_dir
        elif self._rows:
            folder = self._rows[0].file_path.parent
        if folder and folder.exists():
            # Run in a background thread so Explorer never blocks the UI
            threading.Thread(
                target=lambda: os.startfile(str(folder)),
                daemon=True
            ).start()

    def _show_error(self, msg: str) -> None:
        import tkinter.messagebox as mb
        mb.showerror("FileZipper", msg)
