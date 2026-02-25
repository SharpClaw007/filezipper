# filezipper.spec — PyInstaller build spec
# Usage: pyinstaller filezipper.spec --clean --noconfirm
# Output: dist/FileZipper.exe

import sys
import os
import site

block_cipher = None

# ── Locate customtkinter package directory ────────────────────────────────────
def find_package_dir(pkg_name):
    for sp in site.getsitepackages():
        candidate = os.path.join(sp, pkg_name)
        if os.path.isdir(candidate):
            return candidate
    # fallback: importlib
    import importlib.util
    spec = importlib.util.find_spec(pkg_name)
    if spec and spec.submodule_search_locations:
        return list(spec.submodule_search_locations)[0]
    return None

ctk_dir = find_package_dir('customtkinter')
tkdnd_dir = find_package_dir('tkinterdnd2')

datas = []
if ctk_dir:
    datas.append((ctk_dir, 'customtkinter'))
if tkdnd_dir:
    datas.append((tkdnd_dir, 'tkinterdnd2'))
datas.append(('assets', 'assets'))

# FFmpeg bundled as DATA files (not binaries) so PyInstaller skips DLL analysis.
# They extract to _MEIPASS at runtime and are found by resolve_ffmpeg().
datas_ffmpeg = []
if os.path.exists('bin/ffmpeg.exe'):
    datas_ffmpeg.append(('bin/ffmpeg.exe', '.'))
if os.path.exists('bin/ffprobe.exe'):
    datas_ffmpeg.append(('bin/ffprobe.exe', '.'))
datas.extend(datas_ffmpeg)

binaries = []

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        'PIL._tkinter_finder',
        'PIL.Image',
        'PIL.ImageDraw',
        'PIL.ImageSequence',
        'customtkinter',
        'tkinterdnd2',
        'lzma',
        'brotli',
        'gzip',
        'zipfile',
        'json',
        'pypdf',
        'pypdf.generic',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'numpy', 'scipy', 'pandas', 'IPython', 'jupyter'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='FileZipper',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,             # set True if UPX is installed to reduce size
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico',
)
