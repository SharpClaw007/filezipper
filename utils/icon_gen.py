import io
import os
import struct
from pathlib import Path


def _build_ico(frames) -> bytes:
    """Build a valid multi-size ICO file from a list of PIL RGBA Images."""
    count = len(frames)
    header = struct.pack('<HHH', 0, 1, count)  # reserved=0, type=1 (ICO), count

    images_data = []
    for img in frames:
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        images_data.append(buf.getvalue())

    # Directory entries (16 bytes each); image data follows
    offset = 6 + 16 * count
    dir_entries = b''
    for img, data in zip(frames, images_data):
        w, h = img.size
        w_byte = 0 if w >= 256 else w
        h_byte = 0 if h >= 256 else h
        entry = struct.pack('<BBBBHHII',
                            w_byte, h_byte,
                            0, 0,   # color count, reserved
                            1, 32,  # planes, bit depth
                            len(data), offset)
        dir_entries += entry
        offset += len(data)

    return header + dir_entries + b''.join(images_data)


def generate_icon(output_path: str) -> None:
    """Generate a multi-resolution .ico file using Pillow (no external assets)."""
    from PIL import Image, ImageDraw

    sizes = [16, 32, 48, 64, 128, 256]
    frames = []

    for size in sizes:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Background: rounded rectangle, deep navy
        r = max(2, size // 6)
        draw.rounded_rectangle(
            [0, 0, size - 1, size - 1],
            radius=r,
            fill=(28, 42, 90, 255)
        )

        cx = size // 2
        lw = max(1, size // 14)

        # Vertical arrow shaft
        arrow_top = size // 5
        arrow_mid = int(size * 0.58)
        draw.line([(cx, arrow_top), (cx, arrow_mid)],
                  fill=(255, 255, 255, 255), width=lw)

        # Arrowhead triangle pointing down
        tip_y = int(size * 0.73)
        wing = max(2, size // 5)
        draw.polygon(
            [(cx, tip_y), (cx - wing, arrow_mid), (cx + wing, arrow_mid)],
            fill=(255, 255, 255, 255)
        )

        # Horizontal baseline (blue accent)
        base_y = int(size * 0.84)
        pad = max(2, size // 8)
        draw.line([(pad, base_y), (size - pad, base_y)],
                  fill=(80, 160, 255, 255), width=max(1, lw))

        frames.append(img)

    abs_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(abs_dir, exist_ok=True)
    ico_data = _build_ico(frames)
    with open(output_path, 'wb') as f:
        f.write(ico_data)


def ensure_icon(path: str = "assets/icon.ico") -> None:
    """Generate the icon if it doesn't already exist or is too small."""
    base = Path(__file__).parent.parent
    abs_path = base / path
    if not abs_path.exists() or abs_path.stat().st_size < 500:
        generate_icon(str(abs_path))
