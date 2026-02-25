import gzip
import io
import lzma
import shutil
import zipfile
from pathlib import Path
from typing import Callable

from .base import CompressionJob, CompressionResult
from utils.file_utils import derive_output_path, check_disk_space

TEXT_EXTS = {'.txt', '.csv', '.json', '.xml', '.html', '.htm', '.md', '.log',
             '.yaml', '.yml', '.ini', '.cfg', '.toml', '.rst', '.rtf'}
OFFICE_EXTS = {'.docx', '.xlsx', '.pptx', '.odt', '.ods', '.odp'}
ARCHIVE_EXTS = {'.zip', '.tar', '.gz', '.7z', '.rar', '.xz', '.bz2'}
PDF_EXT = {'.pdf'}


class DocumentCompressor(CompressionJob):

    def compress(self, progress_cb: Callable[[float], None]) -> CompressionResult:
        original_bytes = self.file_path.stat().st_size

        if original_bytes <= self.target_bytes:
            return CompressionResult(
                success=True, output_path=self.file_path,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="Already at or below target size"
            )

        if not check_disk_space(self.file_path.parent, original_bytes):
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="Insufficient disk space."
            )

        ext = self.file_path.suffix.lower()

        try:
            if ext in TEXT_EXTS:
                return self._compress_text(original_bytes, progress_cb)
            elif ext in OFFICE_EXTS:
                return self._compress_office(original_bytes, progress_cb)
            elif ext in PDF_EXT:
                return self._compress_pdf(original_bytes, progress_cb)
            elif ext in ARCHIVE_EXTS:
                return self._compress_archive(original_bytes, progress_cb)
            else:
                return self._compress_generic(original_bytes, progress_cb)
        except Exception as e:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=0,
                message=str(e)
            )

    def _compress_text(self, original_bytes: int, progress_cb) -> CompressionResult:
        data = self.file_path.read_bytes()
        algorithms = [
            ('lzma', self._lzma_compress, '.xz'),
            ('gzip', self._gzip_compress, '.gz'),
            ('zlib', self._zlib_compress, '.zz'),
        ]
        # Try brotli if available
        try:
            import brotli as _brotli
            algorithms.insert(1, ('brotli', self._brotli_compress, '.br'))
        except ImportError:
            pass

        for i, (name, fn, new_ext) in enumerate(algorithms):
            progress_cb((i + 1) / (len(algorithms) + 1))
            try:
                compressed = fn(data)
                if len(compressed) <= self.target_bytes:
                    output_path = derive_output_path(
                        self.file_path, "_compressed",
                        self.file_path.suffix + new_ext
                    )
                    output_path.write_bytes(compressed)
                    progress_cb(1.0)
                    return CompressionResult(
                        success=True, output_path=output_path,
                        original_bytes=original_bytes,
                        achieved_bytes=len(compressed),
                        message=f"Compressed with {name} (saved as {output_path.name})",
                        format_changed=True
                    )
            except Exception:
                continue

        # Best effort: save with lzma even if over target
        try:
            compressed = self._lzma_compress(data)
            output_path = derive_output_path(
                self.file_path, "_compressed", self.file_path.suffix + '.xz'
            )
            output_path.write_bytes(compressed)
            return CompressionResult(
                success=len(compressed) <= self.target_bytes,
                output_path=output_path,
                original_bytes=original_bytes,
                achieved_bytes=len(compressed),
                message=f"Compressed to .xz — closest achievable: {len(compressed)/1024**2:.1f} MB",
                format_changed=True
            )
        except Exception as e:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=0,
                message=f"Compression failed: {e}"
            )

    def _compress_office(self, original_bytes: int, progress_cb) -> CompressionResult:
        """Re-zip Office XML documents at maximum deflate level."""
        output_path = derive_output_path(self.file_path, "_compressed")
        progress_cb(0.1)
        try:
            with zipfile.ZipFile(self.file_path, 'r') as zin:
                with zipfile.ZipFile(output_path, 'w',
                                     compression=zipfile.ZIP_DEFLATED,
                                     compresslevel=9) as zout:
                    items = zin.infolist()
                    for i, item in enumerate(items):
                        progress_cb(0.1 + 0.85 * (i / len(items)))
                        zout.writestr(item, zin.read(item.filename))
        except Exception as e:
            if output_path.exists():
                output_path.unlink()
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=0,
                message=f"Office re-zip failed: {e}"
            )

        progress_cb(1.0)
        achieved = output_path.stat().st_size

        # If re-zipping made it larger, discard
        if achieved >= original_bytes:
            output_path.unlink()
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="File is already at maximum compression."
            )

        return CompressionResult(
            success=achieved <= self.target_bytes,
            output_path=output_path,
            original_bytes=original_bytes,
            achieved_bytes=achieved,
            message="" if achieved <= self.target_bytes
                    else f"Closest achievable: {achieved/1024**2:.1f} MB"
        )

    def _compress_pdf(self, original_bytes: int, progress_cb) -> CompressionResult:
        """Compress a PDF by recompressing embedded images, always outputting a .pdf."""
        output_path = derive_output_path(self.file_path, "_compressed", ".pdf")

        # ── Attempt 1: Ghostscript (best quality, if installed) ───────────────
        gs = shutil.which('gs') or shutil.which('gswin64c') or shutil.which('gswin32c')
        if gs:
            import subprocess
            progress_cb(0.1)
            for setting in ('/ebook', '/screen'):
                try:
                    cmd = [
                        gs, '-sDEVICE=pdfwrite', '-dCompatibilityLevel=1.4',
                        f'-dPDFSETTINGS={setting}',
                        '-dNOPAUSE', '-dQUIET', '-dBATCH',
                        f'-sOutputFile={output_path}', str(self.file_path)
                    ]
                    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
                    progress_cb(0.9)
                    if output_path.exists():
                        achieved = output_path.stat().st_size
                        if achieved < original_bytes:
                            hit = achieved <= self.target_bytes
                            progress_cb(1.0)
                            return CompressionResult(
                                success=hit,
                                output_path=output_path,
                                original_bytes=original_bytes,
                                achieved_bytes=achieved,
                                message="" if hit
                                        else f"Closest achievable: {achieved/1024**2:.1f} MB"
                            )
                        output_path.unlink(missing_ok=True)
                except Exception:
                    if output_path.exists():
                        output_path.unlink(missing_ok=True)

        # ── Attempt 2: pypdf image recompression ──────────────────────────────
        # Walk every page, find XObject images, recompress them as JPEG at
        # progressively lower quality until the target size is reached.
        progress_cb(0.15)
        try:
            result = self._recompress_pdf_images(output_path, progress_cb)
            if result is not None:
                return result
        except Exception:
            if output_path.exists():
                output_path.unlink(missing_ok=True)

        # ── Final fallback ────────────────────────────────────────────────────
        return CompressionResult(
            success=False, output_path=None,
            original_bytes=original_bytes, achieved_bytes=original_bytes,
            message="PDF images are already at maximum compression. "
                    "Install Ghostscript for deeper PDF compression."
        )

    def _recompress_pdf_images(self, output_path: Path,
                                progress_cb) -> 'CompressionResult | None':
        """
        Use pypdf to walk all image XObjects and recompress them as JPEG
        at decreasing quality steps until the file fits the target size.
        Returns a CompressionResult on any improvement, or None if no change.
        """
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import (
            ArrayObject, DecodedStreamObject, DictionaryObject,
            NameObject, NumberObject,
        )
        from PIL import Image
        import io as _io

        original_bytes = self.file_path.stat().st_size

        # Quality levels to try in order — stop as soon as target is met
        quality_steps = [85, 75, 60, 45, 30, 15]

        for step_idx, jpeg_quality in enumerate(quality_steps):
            progress_cb(0.15 + 0.75 * (step_idx / len(quality_steps)))

            reader = None
            try:
                reader = PdfReader(str(self.file_path))
                writer = PdfWriter()

                # Copy all pages
                for page in reader.pages:
                    writer.add_page(page)

                # Copy metadata
                if reader.metadata:
                    writer.add_metadata(dict(reader.metadata))

                images_found = 0
                images_changed = 0

                # Walk every page's resource XObjects
                for page in writer.pages:
                    resources = page.get('/Resources')
                    if not resources:
                        continue
                    xobjects = resources.get('/XObject')
                    if not xobjects:
                        continue

                    for key in list(xobjects.keys()):
                        xobj = xobjects[key].get_object()
                        if xobj.get('/Subtype') != '/Image':
                            continue

                        images_found += 1
                        width = int(xobj.get('/Width', 0))
                        height = int(xobj.get('/Height', 0))
                        color_space = xobj.get('/ColorSpace', '/DeviceRGB')
                        bpc = int(xobj.get('/BitsPerComponent', 8))

                        if width == 0 or height == 0 or bpc != 8:
                            continue

                        try:
                            raw = xobj.get_data()
                        except Exception:
                            continue

                        # Determine PIL mode from ColorSpace
                        if color_space == '/DeviceRGB':
                            mode = 'RGB'
                            expected = width * height * 3
                        elif color_space == '/DeviceGray':
                            mode = 'L'
                            expected = width * height
                        elif color_space == '/DeviceCMYK':
                            mode = 'CMYK'
                            expected = width * height * 4
                        else:
                            continue  # indexed / ICC / pattern — skip

                        if len(raw) != expected:
                            continue  # size mismatch means compressed data leaked through

                        # Re-encode as JPEG at target quality
                        try:
                            img = Image.frombytes(mode, (width, height), raw)
                            if mode == 'CMYK':
                                img = img.convert('RGB')
                                mode = 'RGB'
                            buf = _io.BytesIO()
                            img.save(buf, format='JPEG', quality=jpeg_quality,
                                     optimize=True)
                            jpeg_bytes = buf.getvalue()
                        except Exception:
                            continue

                        if len(jpeg_bytes) >= len(raw):
                            continue  # JPEG would be bigger — skip this image

                        # Replace the stream with the JPEG-compressed version
                        new_stream = DecodedStreamObject()
                        new_stream.update({
                            NameObject('/Type'):             NameObject('/XObject'),
                            NameObject('/Subtype'):          NameObject('/Image'),
                            NameObject('/Width'):            NumberObject(width),
                            NameObject('/Height'):           NumberObject(height),
                            NameObject('/ColorSpace'):       NameObject('/DeviceRGB' if mode == 'RGB' else '/DeviceGray'),
                            NameObject('/BitsPerComponent'): NumberObject(8),
                            NameObject('/Filter'):           NameObject('/DCTDecode'),
                        })
                        new_stream._data = jpeg_bytes
                        xobjects[key] = new_stream
                        images_changed += 1

                if images_changed == 0:
                    return None  # no compressible images found at all

                # Write out and check size
                buf = _io.BytesIO()
                writer.write(buf)
                new_bytes = buf.getvalue()

                if len(new_bytes) >= original_bytes:
                    continue  # this quality level made things worse — try lower

                output_path.write_bytes(new_bytes)
                achieved = len(new_bytes)
                progress_cb(1.0)
                hit = achieved <= self.target_bytes

                msg = ""
                if not hit:
                    msg = f"Closest achievable: {achieved/1024**2:.1f} MB"
                elif images_changed < images_found:
                    msg = f"Recompressed {images_changed}/{images_found} images"

                return CompressionResult(
                    success=hit,
                    output_path=output_path,
                    original_bytes=original_bytes,
                    achieved_bytes=achieved,
                    message=msg
                )

            except Exception:
                if output_path.exists():
                    output_path.unlink(missing_ok=True)
                continue
            finally:
                if reader is not None:
                    try:
                        reader.stream.close()
                    except Exception:
                        pass

        return None

    def _compress_archive(self, original_bytes: int, progress_cb) -> CompressionResult:
        """Re-compress existing archives with lzma."""
        data = self.file_path.read_bytes()
        progress_cb(0.3)
        compressed = self._lzma_compress(data)
        progress_cb(0.9)

        # Only abort if compression made the file larger or identical
        if len(compressed) >= original_bytes:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="File is already compressed; cannot reduce further."
            )

        output_path = derive_output_path(
            self.file_path, "_compressed", self.file_path.suffix + '.xz'
        )
        output_path.write_bytes(compressed)
        progress_cb(1.0)
        hit_target = len(compressed) <= self.target_bytes
        return CompressionResult(
            success=hit_target,
            output_path=output_path,
            original_bytes=original_bytes,
            achieved_bytes=len(compressed),
            message=f"Saved as {output_path.name}" if hit_target
                    else f"Closest achievable: {len(compressed)/1024**2:.1f} MB (saved as {output_path.name})",
            format_changed=True
        )

    def _compress_generic(self, original_bytes: int, progress_cb) -> CompressionResult:
        """Generic fallback: lzma compress anything."""
        data = self.file_path.read_bytes()
        progress_cb(0.3)
        compressed = self._lzma_compress(data)
        progress_cb(0.9)

        # Only abort if compression made the file larger or identical
        if len(compressed) >= original_bytes:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="File is already compressed; cannot reduce further."
            )

        output_path = derive_output_path(
            self.file_path, "_compressed", self.file_path.suffix + '.xz'
        )
        output_path.write_bytes(compressed)
        progress_cb(1.0)
        hit_target = len(compressed) <= self.target_bytes
        return CompressionResult(
            success=hit_target,
            output_path=output_path,
            original_bytes=original_bytes,
            achieved_bytes=len(compressed),
            message=f"Saved as {output_path.name}" if hit_target
                    else f"Closest achievable: {len(compressed)/1024**2:.1f} MB (saved as {output_path.name})",
            format_changed=True
        )

    @staticmethod
    def _lzma_compress(data: bytes) -> bytes:
        return lzma.compress(data, preset=9)

    @staticmethod
    def _gzip_compress(data: bytes) -> bytes:
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=9) as f:
            f.write(data)
        return buf.getvalue()

    @staticmethod
    def _zlib_compress(data: bytes) -> bytes:
        import zlib
        return zlib.compress(data, level=9)

    @staticmethod
    def _brotli_compress(data: bytes) -> bytes:
        import brotli
        return brotli.compress(data, quality=11)
