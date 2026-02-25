import math
from io import BytesIO
from pathlib import Path
from typing import Callable

from PIL import Image, ImageSequence

from .base import CompressionJob, CompressionResult
from utils.file_utils import derive_output_path, check_disk_space


class ImageCompressor(CompressionJob):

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

        try:
            img = Image.open(self.file_path)
            ext = self.file_path.suffix.lower()

            if ext == '.gif':
                return self._compress_gif(img, original_bytes, progress_cb)
            elif ext in ('.jpg', '.jpeg'):
                return self._compress_jpeg(img, ext, original_bytes, progress_cb)
            elif ext == '.webp':
                return self._compress_webp(img, original_bytes, progress_cb)
            elif ext == '.png':
                return self._compress_png(img, original_bytes, progress_cb)
            else:
                # BMP, TIFF, and others: convert to JPEG
                return self._compress_to_jpeg(img, original_bytes, progress_cb,
                                               format_changed=True)
        except Exception as e:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=0,
                message=str(e)
            )

    def _compress_jpeg(self, img: Image.Image, ext: str,
                        original_bytes: int, progress_cb) -> CompressionResult:
        img = self._flatten_alpha(img)
        output_path = derive_output_path(self.file_path, "_compressed", ext)
        # Pillow format name for JPEG must be 'JPEG', not 'JPG'
        fmt = 'JPEG' if ext in ('.jpg', '.jpeg') else ext.lstrip('.').upper()
        best_quality, best_buf = self._binary_search_quality(img, fmt, progress_cb)

        if best_buf is None:
            # Even quality=1 too large: reduce resolution
            img = self._reduce_resolution(img)
            best_buf = BytesIO()
            img.save(best_buf, format='JPEG', quality=1, optimize=True)
            progress_cb(1.0)

        output_path.write_bytes(best_buf.getvalue())
        achieved = output_path.stat().st_size
        return self._make_result(achieved, original_bytes, output_path)

    def _compress_webp(self, img: Image.Image,
                        original_bytes: int, progress_cb) -> CompressionResult:
        output_path = derive_output_path(self.file_path, "_compressed", ".webp")
        best_quality, best_buf = self._binary_search_quality(img, 'WEBP', progress_cb)

        if best_buf is None:
            img = self._reduce_resolution(img)
            best_buf = BytesIO()
            img.save(best_buf, format='WEBP', quality=1)
            progress_cb(1.0)

        output_path.write_bytes(best_buf.getvalue())
        achieved = output_path.stat().st_size
        return self._make_result(achieved, original_bytes, output_path)

    def _compress_png(self, img: Image.Image,
                       original_bytes: int, progress_cb) -> CompressionResult:
        output_path = derive_output_path(self.file_path, "_compressed", ".png")

        # Attempt 1: lossless max compression
        progress_cb(0.2)
        buf = BytesIO()
        img.save(buf, format='PNG', optimize=True, compress_level=9)
        if buf.tell() <= self.target_bytes:
            output_path.write_bytes(buf.getvalue())
            progress_cb(1.0)
            return self._make_result(buf.tell(), original_bytes, output_path)

        # Attempt 2: quantize to 256 colors
        progress_cb(0.4)
        try:
            quantized = img.quantize(colors=256)
            buf2 = BytesIO()
            quantized.save(buf2, format='PNG', optimize=True)
            if buf2.tell() <= self.target_bytes:
                output_path.write_bytes(buf2.getvalue())
                progress_cb(1.0)
                return self._make_result(buf2.tell(), original_bytes, output_path)
        except Exception:
            pass

        # Attempt 3: convert to JPEG (lossy fallback)
        progress_cb(0.5)
        return self._compress_to_jpeg(img, original_bytes, progress_cb,
                                       format_changed=True)

    def _compress_gif(self, img: Image.Image,
                       original_bytes: int, progress_cb) -> CompressionResult:
        output_path = derive_output_path(self.file_path, "_compressed", ".gif")
        frames = list(ImageSequence.Iterator(img))
        if not frames:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="GIF has no frames."
            )
        n_colors_list = [256, 128, 64, 32, 16, 8]

        for i, n_colors in enumerate(n_colors_list):
            progress_cb((i + 1) / len(n_colors_list))
            try:
                quantized_frames = [f.quantize(colors=n_colors) for f in frames]
                buf = BytesIO()
                quantized_frames[0].save(
                    buf, format='GIF', save_all=True,
                    append_images=quantized_frames[1:],
                    optimize=True, loop=0
                )
                if buf.tell() <= self.target_bytes:
                    output_path.write_bytes(buf.getvalue())
                    return self._make_result(buf.tell(), original_bytes, output_path)
            except Exception:
                continue

        # Try saving single-frame at lowest quality
        buf = BytesIO()
        frames[0].quantize(colors=4).save(buf, format='GIF', optimize=True)
        output_path.write_bytes(buf.getvalue())
        achieved = buf.tell()
        return self._make_result(achieved, original_bytes, output_path)

    def _compress_to_jpeg(self, img: Image.Image, original_bytes: int,
                           progress_cb, format_changed: bool = False) -> CompressionResult:
        img = self._flatten_alpha(img)
        output_path = derive_output_path(self.file_path, "_compressed", ".jpg")
        best_quality, best_buf = self._binary_search_quality(img, 'JPEG', progress_cb)

        if best_buf is None:
            img = self._reduce_resolution(img)
            best_buf = BytesIO()
            img.save(best_buf, format='JPEG', quality=1, optimize=True)
            progress_cb(1.0)

        output_path.write_bytes(best_buf.getvalue())
        achieved = output_path.stat().st_size
        msg = "Converted to JPEG for compression" if format_changed else ""
        return self._make_result(achieved, original_bytes, output_path,
                                  message=msg, format_changed=format_changed)

    def _binary_search_quality(self, img: Image.Image, fmt: str,
                                progress_cb) -> tuple[int | None, BytesIO | None]:
        """Binary search quality 1-95. Returns (best_quality, best_buf) or (None, None)."""
        lo, hi = 1, 95
        best_quality = None
        best_buf = None

        for iteration in range(12):
            progress_cb((iteration + 1) / 13)
            mid = (lo + hi) // 2
            buf = BytesIO()
            save_kwargs = {'format': fmt, 'optimize': True}
            if fmt in ('JPEG', 'WEBP'):
                save_kwargs['quality'] = mid
            try:
                img.save(buf, **save_kwargs)
            except Exception:
                break

            size = buf.tell()
            if size <= self.target_bytes:
                best_quality = mid
                best_buf = buf
                lo = mid + 1
            else:
                hi = mid - 1

            if lo > hi:
                break

        return best_quality, best_buf

    def _flatten_alpha(self, img: Image.Image) -> Image.Image:
        """Flatten any alpha channel onto a white background, return RGB image."""
        if img.mode in ('RGBA', 'LA', 'PA'):
            # Convert palette+alpha or luminance+alpha to RGBA first (single step)
            rgba = img.convert('RGBA')
            background = Image.new('RGB', rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[3])
            return background
        if img.mode != 'RGB':
            return img.convert('RGB')
        return img

    def _reduce_resolution(self, img: Image.Image) -> Image.Image:
        """Scale image down so it fits the target size at quality=1."""
        buf = BytesIO()
        img.save(buf, format='JPEG', quality=1)
        current_size = buf.tell()
        if current_size <= 0:
            return img
        scale = math.sqrt(self.target_bytes / current_size) * 0.85
        scale = min(scale, 1.0)
        new_w = max(1, int(img.width * scale))
        new_h = max(1, int(img.height * scale))
        return img.resize((new_w, new_h), Image.LANCZOS)

    def _make_result(self, achieved: int, original_bytes: int,
                      output_path: Path, message: str = "",
                      format_changed: bool = False) -> CompressionResult:
        return CompressionResult(
            success=achieved <= self.target_bytes,
            output_path=output_path,
            original_bytes=original_bytes,
            achieved_bytes=achieved,
            message=message or (
                "" if achieved <= self.target_bytes
                else f"Closest achievable: {achieved / 1024**2:.1f} MB"
            ),
            format_changed=format_changed
        )
