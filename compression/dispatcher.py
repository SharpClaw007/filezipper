from pathlib import Path
from .base import CompressionJob

VIDEO_EXTS = {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv', '.wmv', '.m4v', '.3gp'}
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tiff', '.tif'}
DOCUMENT_EXTS = {
    '.txt', '.csv', '.json', '.xml', '.html', '.htm', '.md', '.log',
    '.pdf', '.docx', '.xlsx', '.pptx', '.doc', '.xls', '.ppt',
    '.zip', '.tar', '.gz', '.7z', '.rar', '.xz', '.bz2',
}


def classify(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTS:
        return 'video'
    if ext in IMAGE_EXTS:
        return 'image'
    if ext in DOCUMENT_EXTS:
        return 'document'
    return 'generic'


def get_compressor(path: Path, target_bytes: int) -> CompressionJob:
    category = classify(path)
    if category == 'video':
        from .video import VideoCompressor
        return VideoCompressor(path, target_bytes)
    if category == 'image':
        from .image import ImageCompressor
        return ImageCompressor(path, target_bytes)
    # document and generic both use DocumentCompressor
    from .document import DocumentCompressor
    return DocumentCompressor(path, target_bytes)
