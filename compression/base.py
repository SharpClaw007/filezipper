from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class CompressionResult:
    success: bool
    output_path: Path | None
    original_bytes: int
    achieved_bytes: int
    message: str = ""
    format_changed: bool = False


class CompressionJob(ABC):
    def __init__(self, file_path: Path, target_bytes: int):
        self.file_path = file_path
        self.target_bytes = target_bytes

    @abstractmethod
    def compress(self, progress_cb: Callable[[float], None]) -> CompressionResult:
        ...
