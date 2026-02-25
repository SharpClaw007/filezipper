import os
import re
import sys
import json
import subprocess
from pathlib import Path

_FFMPEG_PATH: str | None = None
_FFPROBE_PATH: str | None = None


def resolve_ffmpeg() -> tuple[str, str]:
    """Find ffmpeg and ffprobe binaries.

    Search order:
      1. PyInstaller _MEIPASS (bundled inside the .exe — highest priority)
      2. Next to the running .exe (frozen: dist\ffmpeg.exe, or manually placed)
      3. In a bin\ subfolder next to the running .exe
      4. Project source root bin\ (dev mode)
      5. System PATH
    """
    global _FFMPEG_PATH, _FFPROBE_PATH
    if _FFMPEG_PATH and _FFPROBE_PATH:
        return _FFMPEG_PATH, _FFPROBE_PATH

    candidates: list[Path] = []

    # 1. PyInstaller _MEIPASS — where datas are extracted at runtime
    if hasattr(sys, '_MEIPASS'):
        meipass = Path(sys._MEIPASS)
        candidates.append(meipass)
        candidates.append(meipass / 'bin')

    # 2. Alongside the running executable (manually placed, or dev)
    exe_dir = Path(sys.executable).parent
    candidates.append(exe_dir)
    candidates.append(exe_dir / 'bin')

    # 3. Project source root (dev mode: filezipper/bin/)
    src_root = Path(__file__).parent.parent
    candidates.append(src_root / 'bin')
    candidates.append(src_root)

    for folder in candidates:
        ff = folder / 'ffmpeg.exe'
        ffp = folder / 'ffprobe.exe'
        if ff.exists() and ffp.exists():
            _FFMPEG_PATH = str(ff)
            _FFPROBE_PATH = str(ffp)
            return _FFMPEG_PATH, _FFPROBE_PATH

    # 4. System PATH
    import shutil as sh
    ff_sys = sh.which('ffmpeg')
    ffp_sys = sh.which('ffprobe')
    if ff_sys and ffp_sys:
        _FFMPEG_PATH = ff_sys
        _FFPROBE_PATH = ffp_sys
        return _FFMPEG_PATH, _FFPROBE_PATH

    raise FileNotFoundError(
        "FFmpeg not found.\n\n"
        "Place ffmpeg.exe and ffprobe.exe in the same folder as FileZipper.exe."
    )


def ffmpeg_available() -> bool:
    try:
        resolve_ffmpeg()
        return True
    except FileNotFoundError:
        return False


def _no_window() -> dict:
    """Suppress console window when spawning subprocesses from a frozen exe."""
    if os.name == 'nt':
        return {'creationflags': 0x08000000}  # CREATE_NO_WINDOW
    return {}


def probe_video(input_path: str) -> dict:
    """Run ffprobe and return stream/format info as a dict."""
    _, ffprobe = resolve_ffmpeg()
    cmd = [
        ffprobe, '-v', 'quiet', '-print_format', 'json',
        '-show_streams', '-show_format', input_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True,
                            timeout=60, **_no_window())
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")
    return json.loads(result.stdout)


def get_video_info(input_path: str) -> dict:
    """Return duration_sec, has_audio, width, height for a video file."""
    info = probe_video(input_path)
    duration = float(info.get('format', {}).get('duration', 0))
    has_audio = False
    width, height = 0, 0
    for stream in info.get('streams', []):
        if stream.get('codec_type') == 'audio':
            has_audio = True
        if stream.get('codec_type') == 'video':
            width = stream.get('width', 0)
            height = stream.get('height', 0)
            if not duration:
                duration = float(stream.get('duration', 0))
    return {'duration_sec': duration, 'has_audio': has_audio,
            'width': width, 'height': height}


def parse_ffmpeg_time(line: str) -> float | None:
    """Extract seconds from ffmpeg stderr 'time=HH:MM:SS.ss' output."""
    m = re.search(r'time=(\d+):(\d+):([\d.]+)', line)
    if m:
        h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + mn * 60 + s
    return None


def run_ffmpeg_with_progress(cmd: list[str], duration_sec: float,
                              progress_cb, phase_start: float = 0.0,
                              phase_end: float = 1.0) -> None:
    """Run an FFmpeg command, calling progress_cb(0.0-1.0) as it processes."""
    proc = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
        encoding='utf-8',
        errors='replace',
        **_no_window()
    )
    try:
        for line in proc.stderr:
            t = parse_ffmpeg_time(line)
            if t is not None and duration_sec > 0:
                fraction = min(t / duration_sec, 1.0)
                mapped = phase_start + fraction * (phase_end - phase_start)
                progress_cb(mapped)
    except Exception:
        proc.kill()
        raise
    finally:
        proc.wait()
    if proc.returncode not in (0, None):
        raise RuntimeError(f"FFmpeg exited with code {proc.returncode}")
