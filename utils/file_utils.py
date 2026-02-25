import os
import shutil
from pathlib import Path


def resource_path(relative: str) -> str:
    """Resolve path for both dev and PyInstaller frozen environments."""
    import sys
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def derive_output_path(input_path: Path, suffix: str = "_compressed",
                       new_ext: str | None = None) -> Path:
    """Generate a collision-safe output path in the same directory as input."""
    stem = input_path.stem + suffix
    ext = new_ext if new_ext else input_path.suffix
    candidate = input_path.parent / (stem + ext)
    counter = 1
    while candidate.exists():
        candidate = input_path.parent / f"{stem}_{counter}{ext}"
        counter += 1
    return candidate


def format_size(num_bytes: int) -> str:
    """Human-readable file size string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    elif num_bytes < 1024 ** 3:
        return f"{num_bytes / 1024 ** 2:.2f} MB"
    else:
        return f"{num_bytes / 1024 ** 3:.2f} GB"


def check_disk_space(output_dir: Path, required_bytes: int) -> bool:
    """Return True if there is enough free disk space."""
    try:
        free = shutil.disk_usage(output_dir).free
        return free >= required_bytes * 2
    except Exception:
        return True  # assume OK if we can't check
