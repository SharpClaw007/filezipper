import sys
import os
import ctypes

# ── Ensure the project root is on sys.path so all imports resolve ─────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# ── Windows: set AppUserModelID for proper taskbar pinning ────────────────────
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "FileZipper.App.1.0"
    )
except Exception:
    pass


def main():
    # Generate icon if not present (pure Python, no external assets)
    from utils.icon_gen import ensure_icon
    ensure_icon("assets/icon.ico")

    from app import App
    application = App()
    application.mainloop()


if __name__ == "__main__":
    main()
