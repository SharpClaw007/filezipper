import os
import glob
from pathlib import Path
from typing import Callable

from .base import CompressionJob, CompressionResult
from utils.file_utils import derive_output_path, check_disk_space
from utils.ffmpeg_utils import (
    resolve_ffmpeg, get_video_info, run_ffmpeg_with_progress, ffmpeg_available
)

NULL_DEVICE = 'NUL' if os.name == 'nt' else '/dev/null'
MIN_VIDEO_KBPS = 100
AUDIO_KBPS = 96


class VideoCompressor(CompressionJob):

    def compress(self, progress_cb: Callable[[float], None]) -> CompressionResult:
        original_bytes = self.file_path.stat().st_size

        if original_bytes <= self.target_bytes:
            return CompressionResult(
                success=True,
                output_path=self.file_path,
                original_bytes=original_bytes,
                achieved_bytes=original_bytes,
                message="Already at or below target size"
            )

        if not ffmpeg_available():
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="FFmpeg not found. Place ffmpeg.exe and ffprobe.exe in the bin/ folder."
            )

        if not check_disk_space(self.file_path.parent, original_bytes):
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="Insufficient disk space."
            )

        try:
            info = get_video_info(str(self.file_path))
        except Exception as e:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message=f"Could not probe video: {e}"
            )

        duration = info['duration_sec']
        has_audio = info['has_audio']

        if duration <= 0:
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=original_bytes,
                message="Could not determine video duration."
            )

        output_path = derive_output_path(self.file_path, "_compressed", ".mp4")

        try:
            result = self._two_pass_encode(
                video_kbps=self._calc_video_kbps(duration, has_audio),
                has_audio=has_audio,
                output_path=output_path,
                duration=duration,
                progress_cb=progress_cb,
                phase=(0.0, 1.0)
            )

            if not output_path.exists():
                return CompressionResult(
                    success=False, output_path=None,
                    original_bytes=original_bytes, achieved_bytes=0,
                    message="Encoding failed — output file not created."
                )

            achieved = output_path.stat().st_size

            # If overshot by more than 8%: one correction pass
            if achieved > self.target_bytes * 1.08:
                ratio = achieved / self.target_bytes
                corrected_kbps = max(
                    MIN_VIDEO_KBPS,
                    int(self._calc_video_kbps(duration, has_audio) / ratio * 0.93)
                )
                # Use distinct suffix so path never collides with just-deleted file
                output_path.unlink(missing_ok=True)
                output_path2 = derive_output_path(self.file_path, "_compressed_v2", ".mp4")
                try:
                    self._two_pass_encode(
                        video_kbps=corrected_kbps,
                        has_audio=has_audio,
                        output_path=output_path2,
                        duration=duration,
                        progress_cb=progress_cb,
                        phase=(0.0, 1.0)
                    )
                except Exception:
                    output_path2.unlink(missing_ok=True)
                    raise
                if output_path2.exists():
                    output_path = output_path2
                    achieved = output_path.stat().st_size
                else:
                    return CompressionResult(
                        success=False, output_path=None,
                        original_bytes=original_bytes, achieved_bytes=0,
                        message="Encoding failed during correction pass."
                    )

            if achieved >= original_bytes:
                output_path.unlink(missing_ok=True)
                return CompressionResult(
                    success=False, output_path=None,
                    original_bytes=original_bytes, achieved_bytes=achieved,
                    message="Could not compress further — file may already be highly compressed."
                )

            tolerance = self.target_bytes * 0.08
            return CompressionResult(
                success=achieved <= self.target_bytes + tolerance,
                output_path=output_path,
                original_bytes=original_bytes,
                achieved_bytes=achieved,
                message="" if achieved <= self.target_bytes + tolerance
                        else f"Closest achievable: {achieved / 1024**2:.1f} MB",
                format_changed=(self.file_path.suffix.lower() != '.mp4')
            )

        except Exception as e:
            if output_path.exists():
                output_path.unlink(missing_ok=True)
            return CompressionResult(
                success=False, output_path=None,
                original_bytes=original_bytes, achieved_bytes=0,
                message=str(e)
            )
        finally:
            self._cleanup_passlog()

    def _calc_video_kbps(self, duration: float, has_audio: bool) -> int:
        total_kbps = (self.target_bytes * 8) / duration / 1000
        audio = AUDIO_KBPS if has_audio else 0
        video_kbps = int(total_kbps - audio)
        if video_kbps < MIN_VIDEO_KBPS:
            video_kbps = MIN_VIDEO_KBPS
        return video_kbps

    def _two_pass_encode(self, video_kbps: int, has_audio: bool,
                          output_path: Path, duration: float,
                          progress_cb, phase: tuple) -> None:
        ffmpeg, _ = resolve_ffmpeg()
        ps, pe = phase

        pass1 = [
            ffmpeg, '-y', '-i', str(self.file_path),
            '-c:v', 'libx264',
            '-b:v', f'{video_kbps}k',
            '-pass', '1',
            '-an',
            '-f', 'null', NULL_DEVICE
        ]
        pass2 = [
            ffmpeg, '-y', '-i', str(self.file_path),
            '-c:v', 'libx264',
            '-b:v', f'{video_kbps}k',
            '-pass', '2',
            '-movflags', '+faststart',
        ]
        if has_audio:
            pass2 += ['-c:a', 'aac', '-b:a', f'{AUDIO_KBPS}k']
        else:
            pass2 += ['-an']
        pass2.append(str(output_path))

        run_ffmpeg_with_progress(pass1, duration, progress_cb,
                                  phase_start=ps, phase_end=ps + (pe - ps) * 0.45)
        run_ffmpeg_with_progress(pass2, duration, progress_cb,
                                  phase_start=ps + (pe - ps) * 0.45, phase_end=pe)

    @staticmethod
    def _cleanup_passlog():
        for f in glob.glob('ffmpeg2pass*.log') + glob.glob('ffmpeg2pass*.log.mbtree'):
            try:
                os.remove(f)
            except OSError:
                pass
