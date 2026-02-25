from pathlib import Path

import customtkinter as ctk

from compression.base import CompressionResult
from compression.dispatcher import classify
from utils.file_utils import format_size

TYPE_COLORS = {
    'video':    ('#1a6fa0', '#2196F3'),
    'image':    ('#2e7d32', '#4CAF50'),
    'document': ('#6a1fa0', '#9C27B0'),
    'generic':  ('#7a5c1e', '#FF9800'),
}


class FileRow(ctk.CTkFrame):
    """Represents one file in the batch list with controls and status."""

    def __init__(self, master, file_path: Path, remove_cb, **kwargs):
        super().__init__(master, **kwargs)
        self.file_path = file_path
        self._remove_cb = remove_cb
        self._build()

    def _build(self):
        self.configure(
            fg_color=("gray92", "gray15"),
            corner_radius=8,
            border_width=1,
            border_color=("gray80", "gray30")
        )
        self.grid_columnconfigure(1, weight=1)

        # --- Row 1: filename, type badge, size, target input, remove button ---
        category = classify(self.file_path)
        light_col, dark_col = TYPE_COLORS.get(category, TYPE_COLORS['generic'])
        original_bytes = self.file_path.stat().st_size

        # Type badge
        badge = ctk.CTkLabel(
            self,
            text=category.upper(),
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color=(light_col, dark_col),
            text_color="white",
            corner_radius=4,
            width=64, height=20,
            padx=4
        )
        badge.grid(row=0, column=0, padx=(8, 6), pady=(8, 2), sticky="w")

        # Filename
        name = self.file_path.name
        if len(name) > 38:
            name = name[:17] + '...' + name[-18:]
        name_label = ctk.CTkLabel(
            self, text=name,
            font=ctk.CTkFont(size=12),
            anchor="w"
        )
        name_label.grid(row=0, column=1, padx=2, pady=(8, 2), sticky="w")

        # Original size
        ctk.CTkLabel(
            self,
            text=format_size(original_bytes),
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60"),
            width=70, anchor="e"
        ).grid(row=0, column=2, padx=4, pady=(8, 2))

        ctk.CTkLabel(
            self, text="→",
            font=ctk.CTkFont(size=13)
        ).grid(row=0, column=3, padx=2, pady=(8, 2))

        # Target size entry (MB)
        self._target_var = ctk.StringVar(value="")
        target_entry = ctk.CTkEntry(
            self,
            textvariable=self._target_var,
            width=60,
            placeholder_text="MB",
            justify="center"
        )
        target_entry.grid(row=0, column=4, padx=(2, 1), pady=(8, 2))

        ctk.CTkLabel(
            self, text="MB",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        ).grid(row=0, column=5, padx=(1, 6), pady=(8, 2))

        # Remove button
        ctk.CTkButton(
            self, text="✕", width=26, height=26,
            fg_color="transparent",
            hover_color=("gray80", "gray25"),
            text_color=("gray50", "gray60"),
            command=lambda: self._remove_cb(self)
        ).grid(row=0, column=6, padx=(2, 6), pady=(8, 2))

        # --- Row 2: progress bar + status label ---
        self._progress = ctk.CTkProgressBar(self, height=8)
        self._progress.set(0)
        self._progress.grid(row=1, column=0, columnspan=6, padx=8, pady=(2, 2),
                            sticky="ew")

        self._status_label = ctk.CTkLabel(
            self, text="",
            font=ctk.CTkFont(size=10),
            text_color=("gray50", "gray60"),
            anchor="w"
        )
        self._status_label.grid(row=2, column=0, columnspan=7, padx=10,
                                 pady=(0, 6), sticky="w")

    def get_target_bytes(self) -> int | None:
        """Return target size in bytes, or None if not set / invalid."""
        val = self._target_var.get().strip()
        if not val:
            return None
        try:
            mb = float(val)
            if mb <= 0:
                return None
            return int(mb * 1024 * 1024)
        except ValueError:
            return None

    def set_target_mb(self, mb: float) -> None:
        self._target_var.set(str(int(mb)) if mb == int(mb) else f"{mb:.1f}")

    def set_progress(self, fraction: float) -> None:
        self._progress.set(min(max(fraction, 0.0), 1.0))
        self._status_label.configure(
            text=f"Compressing... {int(fraction * 100)}%",
            text_color=("gray40", "gray70")
        )

    def set_idle(self) -> None:
        self._progress.set(0)
        self._status_label.configure(text="", text_color=("gray50", "gray60"))

    def set_result(self, result: CompressionResult) -> None:
        self._progress.set(1.0)
        achieved_str = format_size(result.achieved_bytes) if result.achieved_bytes else ""

        if result.success:
            # ✓ green — hit the target
            msg = f"✓  {achieved_str}"
            if result.message:
                msg += f"  —  {result.message}"
            self._status_label.configure(text=msg, text_color=("#1a7a1a", "#4CAF50"))
            self._progress.configure(progress_color=("#1a7a1a", "#4CAF50"))

        elif result.output_path is not None:
            # ~ orange — compressed but couldn't reach target; file was still saved
            msg = f"~  {achieved_str}"
            if result.message:
                msg += f"  —  {result.message}"
            else:
                msg += "  —  Couldn't reach target, but file was compressed and saved"
            self._status_label.configure(text=msg, text_color=("#8a5000", "#FFA726"))
            self._progress.configure(progress_color=("#8a5000", "#FFA726"))

        else:
            # ✗ red — nothing was saved at all
            msg = "✗  Failed"
            if result.message:
                msg += f": {result.message}"
            self._status_label.configure(text=msg, text_color=("#a01a1a", "#F44336"))
            self._progress.configure(progress_color=("#a01a1a", "#F44336"))

    def reset(self) -> None:
        self._progress.set(0)
        self._progress.configure(
            progress_color=ctk.ThemeManager.theme["CTkProgressBar"]["progress_color"]
        )
        self._status_label.configure(text="", text_color=("gray50", "gray60"))
