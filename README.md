# FileZipper

A Windows GUI tool for compressing video, image, and document files to a target file size.

![Python](https://img.shields.io/badge/Python-3.10+-blue) ![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey) ![License](https://img.shields.io/badge/License-MIT-green)

## Features

- **Drag-and-drop** files or use the Browse button
- Set a **target size in MB** per file (not a percentage — an actual size goal)
- Supports **video, images, and documents** in one tool
- **Real-time progress bars** per file and overall
- Verifies output file size after compression
- Single `.exe` — no installation needed, pinnable to taskbar

## Supported Formats

| Type | Formats | Method |
|------|---------|--------|
| Video | MP4, MKV, MOV, AVI, WMV, FLV, WebM, ... | FFmpeg two-pass bitrate targeting (libx264) |
| Image | JPEG, PNG, WebP, GIF, BMP, TIFF, ... | Pillow quality binary search + resolution fallback |
| Document | TXT, CSV, JSON, XML, HTML, MD | lzma / brotli / gzip |
| Office | DOCX, XLSX, PPTX | Re-zip with maximum Deflate compression |
| PDF | PDF | Image XObject recompression via pypdf |
| Archive | ZIP, GZ, 7Z, RAR, ... | lzma wrap (aborts if no meaningful gain) |

## Download

Grab the latest **`FileZipper.exe`** from the [Releases](../../releases/latest) page. No installation required — just double-click.

> **Note:** FFmpeg is bundled inside the `.exe`. No separate download needed.

## Usage

1. Download `FileZipper.exe` from Releases
2. Double-click to launch (or right-click → **Pin to taskbar** for quick access)
3. Drag files onto the drop zone, or click **Browse Files**
4. Set a target size (MB) for each file, or use **Apply to all**
5. Click **Compress All**
6. Click **Open Output Folder** when done

Output files are saved alongside the originals with a `_compressed` suffix.

## Build From Source

### Prerequisites

- Python 3.10+
- FFmpeg static build: download `ffmpeg-master-latest-win64-gpl.zip` from [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds/releases/latest) (use the **non-shared** variant), then place `ffmpeg.exe` and `ffprobe.exe` in the `bin\` folder.

### Steps

```bat
git clone https://github.com/YOUR_USERNAME/filezipper.git
cd filezipper

REM Place ffmpeg.exe + ffprobe.exe in bin\

build.bat
```

The script installs all Python dependencies automatically and produces `dist\FileZipper.exe`.

### Python Dependencies

```
customtkinter>=5.2.2
tkinterdnd2>=0.3.0
Pillow>=10.0.0
ffmpeg-python>=0.2.0
brotli>=1.0.9
pypdf>=4.0.0
pyinstaller>=6.0.0
```

## Notes

- Output files are placed in the **same folder as the input file**
- If the file is already at or below the target size, it is skipped
- Video compression outputs `.mp4` regardless of input format
- PNG files will be converted to JPEG if lossless compression can't hit the target
- PDF compression rewrites embedded images at lower JPEG quality; text/vector content is unaffected
- Very aggressive targets (e.g. 100 MB video → 1 MB) may not be fully achievable; the closest result is saved and flagged in orange

## License

MIT
